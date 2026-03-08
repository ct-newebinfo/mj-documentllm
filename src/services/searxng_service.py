# searxng_service.py
"""
SearXNG 網路搜尋服務 (增強版)
提供多來源搜尋、可信度評分、關鍵字擴展等進階功能
"""

import hashlib
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any

import requests
from src.utils import logging

logger = logging.logger

# 快取目錄
CACHE_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "web_cache")
SNAPSHOT_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "web_snapshots")

# 可信度評分規則
CREDIBILITY_RULES = {
    "gov.tw": 95,
    "edu.tw": 90,
    "org.tw": 85,
    "arxiv.org": 90,
    "scholar.google": 90,
    "wikipedia.org": 75,
    "reuters.com": 80,
    "bbc.com": 80,
    "nytimes.com": 80,
    "cna.com.tw": 85,  # 中央社
    "udn.com": 70,
    "ltn.com.tw": 70,
    "chinatimes.com": 70,
}


class EnhancedSearchResult:
    """增強型搜尋結果"""

    def __init__(
        self,
        title: str,
        url: str,
        content: str,
        source_category: str = "general",
        credibility_score: int = 50,
        publish_date: datetime | None = None,
    ):
        self.title = title
        self.url = url
        self.content = content
        self.source_category = source_category
        self.credibility_score = credibility_score
        self.publish_date = publish_date

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "url": self.url,
            "content": self.content,
            "source_category": self.source_category,
            "credibility_score": self.credibility_score,
            "credibility_label": self._get_credibility_label(),
            "publish_date": self.publish_date.isoformat() if self.publish_date else None,
            "freshness_warning": self._get_freshness_warning(),
        }

    def _get_credibility_label(self) -> str:
        if self.credibility_score >= 90:
            return "🟢 高可信度"
        elif self.credibility_score >= 70:
            return "🟡 中可信度"
        else:
            return "🔴 待查證"

    def _get_freshness_warning(self) -> str | None:
        if not self.publish_date:
            return None
        age = datetime.now() - self.publish_date
        if age > timedelta(days=1095):  # 3 years
            return "🔴 資料超過 3 年，可能已過時"
        elif age > timedelta(days=365):  # 1 year
            return "⚠️ 資料超過 1 年"
        return None


class SearXNGService:
    """
    SearXNG 搜尋服務 (增強版)
    提供多來源搜尋、可信度評分、關鍵字擴展等進階功能
    """

    def __init__(self, base_url: str = "http://localhost:4000"):
        self.base_url = base_url
        self._is_available = None
        self._cache: dict[str, dict] = {}
        self._cache_ttl = 600  # 10 minutes
        os.makedirs(CACHE_DIR, exist_ok=True)
        os.makedirs(SNAPSHOT_DIR, exist_ok=True)

    def is_available(self) -> bool:
        """檢查 SearXNG 服務是否可用"""
        if self._is_available is None:
            try:
                response = requests.get(f"{self.base_url}/healthz", timeout=3)
                self._is_available = response.status_code < 500
            except Exception:
                try:
                    response = requests.get(self.base_url, timeout=3)
                    self._is_available = response.status_code < 500
                except Exception:
                    self._is_available = False
        return self._is_available

    def refresh_status(self) -> bool:
        """重新檢查連線狀態"""
        self._is_available = None
        return self.is_available()

    # ==========================================
    # 1. 多來源並行搜尋
    # ==========================================
    def multi_source_search(
        self, query: str, sources: list[str] = None, max_results_per_source: int = 3
    ) -> dict[str, Any]:
        """
        多來源並行搜尋

        Args:
            query: 搜尋查詢
            sources: 來源類別列表，預設 ["general", "news", "science"]
            max_results_per_source: 每個來源最多返回幾筆結果

        Returns:
            合併且去重的搜尋結果
        """
        if sources is None:
            sources = ["general", "news", "science"]

        all_results = []
        seen_urls = set()

        # 使用 ThreadPoolExecutor 進行並行搜尋
        with ThreadPoolExecutor(max_workers=len(sources)) as executor:
            futures = {
                executor.submit(
                    self.search, query, cat, "zh-TW", max_results_per_source
                ): cat
                for cat in sources
            }

            for future in futures:
                cat = futures[future]
                try:
                    result = future.result(timeout=20)
                    if result["success"]:
                        for r in result["results"]:
                            if r["url"] not in seen_urls:
                                seen_urls.add(r["url"])
                                r["source_category"] = cat
                                all_results.append(r)
                except Exception as e:
                    logger.warning(f"Multi-source search failed for {cat}: {e}")

        # 依可信度排序
        for r in all_results:
            r["credibility_score"] = self.score_credibility(r["url"])

        all_results.sort(key=lambda x: x["credibility_score"], reverse=True)

        return {
            "success": len(all_results) > 0,
            "results": all_results,
            "sources_searched": sources,
            "error": None if all_results else "所有來源均無結果",
        }

    # ==========================================
    # 2. 可信度評分
    # ==========================================
    def score_credibility(self, url: str) -> int:
        """
        根據 URL 評估可信度

        Returns:
            0-100 的可信度分數
        """
        url_lower = url.lower()

        for domain, score in CREDIBILITY_RULES.items():
            if domain in url_lower:
                return score

        # 預設分數
        return 50

    # ==========================================
    # 3. 智慧關鍵字擴展
    # ==========================================
    def expand_keywords(self, query: str, llm_service=None, provider: str = None, model_name: str = None, local_url: str = None) -> list[str]:
        """
        使用 LLM 擴展搜尋關鍵字

        Returns:
            擴展後的關鍵字列表
        """
        if not llm_service:
            # 簡單的規則式擴展
            expanded = [query]
            # 添加同義詞
            if "補助" in query:
                expanded.append(query.replace("補助", "補貼"))
            if "計畫" in query:
                expanded.append(query.replace("計畫", "方案"))
            return expanded[:5]

        try:
            prompt = f"""請為以下搜尋查詢生成 3-5 個相關的替代搜尋詞（用於增加搜尋命中率）。

原始查詢: {query}

請直接輸出 JSON 陣列格式，例如: ["關鍵字1", "關鍵字2", "關鍵字3"]
只輸出 JSON，不要有其他文字。"""

            result = llm_service._call_provider(
                provider, model_name, local_url, None,
                system_prompt="你是搜尋專家，請生成相關搜尋詞。",
                user_prompt=prompt
            )

            if "[" in result and "]" in result:
                json_str = result[result.find("["):result.rfind("]") + 1]
                keywords = json.loads(json_str)
                return [query] + keywords[:4]
        except Exception as e:
            logger.warning(f"Keyword expansion failed: {e}")

        return [query]

    # ==========================================
    # 4. 時效性驗證
    # ==========================================
    def extract_publish_date(self, url: str, content: str) -> datetime | None:
        """
        嘗試從 URL 或內容中提取發布日期
        """
        # 從 URL 中提取日期模式
        date_patterns = [
            r"(\d{4})/(\d{1,2})/(\d{1,2})",
            r"(\d{4})-(\d{1,2})-(\d{1,2})",
            r"(\d{4})(\d{2})(\d{2})",
        ]

        for pattern in date_patterns:
            match = re.search(pattern, url)
            if match:
                try:
                    year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
                    if 2000 <= year <= 2030 and 1 <= month <= 12 and 1 <= day <= 31:
                        return datetime(year, month, day)
                except Exception:
                    continue

        # 從內容中提取日期
        for pattern in date_patterns:
            match = re.search(pattern, content)
            if match:
                try:
                    year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
                    if 2000 <= year <= 2030 and 1 <= month <= 12 and 1 <= day <= 31:
                        return datetime(year, month, day)
                except Exception:
                    continue

        return None

    # ==========================================
    # 5. 快取機制
    # ==========================================
    def search_with_cache(
        self, query: str, categories: str = "general", max_results: int = 5
    ) -> dict[str, Any]:
        """
        帶快取的搜尋

        Returns:
            搜尋結果（可能來自快取）
        """
        cache_key = hashlib.md5(f"{query}:{categories}:{max_results}".encode()).hexdigest()
        cache_file = os.path.join(CACHE_DIR, f"{cache_key}.json")

        # 檢查快取
        if os.path.exists(cache_file):
            try:
                with open(cache_file, encoding="utf-8") as f:
                    cached = json.load(f)
                    cached_time = datetime.fromisoformat(cached["cached_at"])
                    if datetime.now() - cached_time < timedelta(seconds=self._cache_ttl):
                        logger.info(f"Cache hit for query: {query}")
                        cached["from_cache"] = True
                        return cached
            except Exception:
                pass

        # 執行搜尋
        result = self.search(query, categories, max_results=max_results)
        result["cached_at"] = datetime.now().isoformat()
        result["from_cache"] = False

        # 儲存快取
        if result["success"]:
            try:
                with open(cache_file, "w", encoding="utf-8") as f:
                    json.dump(result, f, ensure_ascii=False, indent=2)
            except Exception as e:
                logger.warning(f"Failed to cache search result: {e}")

        return result

    # ==========================================
    # 6. 結果摘要
    # ==========================================
    def summarize_results(
        self, results: list[dict], llm_service=None, provider: str = None, model_name: str = None, local_url: str = None
    ) -> str:
        """
        使用 LLM 摘要多個搜尋結果
        """
        if not results:
            return "無搜尋結果可供摘要"

        if not llm_service:
            # 簡單合併
            summary = "搜尋結果摘要：\n"
            for i, r in enumerate(results[:5], 1):
                summary += f"{i}. {r.get('title', '')}: {r.get('content', '')[:100]}...\n"
            return summary

        try:
            contents = "\n---\n".join([
                f"來源 {i+1}: {r.get('title', '')}\n{r.get('content', '')}"
                for i, r in enumerate(results[:5])
            ])

            prompt = f"""請將以下多個搜尋結果摘要為一段 300-500 字的綜合說明：

{contents}

請保留關鍵數據和來源編號，產出簡潔的摘要。"""

            result = llm_service._call_provider(
                provider, model_name, local_url, None,
                system_prompt="你是專業的資訊摘要專家。",
                user_prompt=prompt
            )
            return result
        except Exception as e:
            logger.warning(f"Result summarization failed: {e}")
            return "摘要生成失敗"

    # ==========================================
    # 7. 引用格式化
    # ==========================================
    def format_citation(self, result: dict, style: str = "APA") -> str:
        """
        格式化引用

        Args:
            result: 搜尋結果
            style: 引用格式 (APA, MLA, Chicago)
        """
        title = result.get("title", "無標題")
        url = result.get("url", "")
        date = result.get("publish_date")

        if date:
            try:
                date_obj = datetime.fromisoformat(date)
                date_str = date_obj.strftime("%Y年%m月%d日")
            except Exception:
                date_str = "日期不詳"
        else:
            date_str = "日期不詳"

        access_date = datetime.now().strftime("%Y年%m月%d日")

        if style == "APA":
            return f"{title}. ({date_str}). 取自 {url} (存取日期: {access_date})"
        elif style == "MLA":
            return f'"{title}." Web. {access_date}. <{url}>.'
        else:
            return f"{title}. {url}. 存取日期: {access_date}"

    # ==========================================
    # 8. 原文快照
    # ==========================================
    def save_snapshot(self, url: str, content: str, title: str) -> str | None:
        """
        保存搜尋結果原文快照

        Returns:
            快照檔案路徑
        """
        try:
            url_hash = hashlib.md5(url.encode()).hexdigest()[:12]
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{timestamp}_{url_hash}.json"
            filepath = os.path.join(SNAPSHOT_DIR, filename)

            snapshot = {
                "url": url,
                "title": title,
                "content": content,
                "captured_at": datetime.now().isoformat(),
            }

            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(snapshot, f, ensure_ascii=False, indent=2)

            logger.info(f"Saved web snapshot: {filepath}")
            return filepath
        except Exception as e:
            logger.error(f"Failed to save snapshot: {e}")
            return None

    # ==========================================
    # 基礎搜尋方法（保留原有功能）
    # ==========================================
    def search(
        self,
        query: str,
        categories: str = "general",
        language: str = "zh-TW",
        max_results: int = 5,
    ) -> dict[str, Any]:
        """執行網路搜尋"""
        if not self.is_available():
            return {
                "success": False,
                "results": [],
                "error": "SearXNG 服務未啟動或無法連線",
            }

        try:
            params = {
                "q": query,
                "format": "json",
                "categories": categories,
                "language": language,
            }

            response = requests.get(f"{self.base_url}/search", params=params, timeout=15)

            if response.status_code == 200:
                data = response.json()
                results = []
                for r in data.get("results", [])[:max_results]:
                    result_item = {
                        "title": r.get("title", ""),
                        "url": r.get("url", ""),
                        "content": r.get("content", "")[:300] if r.get("content") else "",
                    }
                    # 添加可信度和日期
                    result_item["credibility_score"] = self.score_credibility(result_item["url"])
                    result_item["publish_date"] = self.extract_publish_date(
                        result_item["url"], result_item["content"]
                    )
                    results.append(result_item)

                return {"success": True, "results": results, "error": None}
            else:
                return {
                    "success": False,
                    "results": [],
                    "error": f"HTTP {response.status_code}",
                }
        except Exception as e:
            return {"success": False, "results": [], "error": str(e)}

    def search_for_context(
        self, query: str, categories: str = "general", max_results: int = 5
    ) -> str:
        """搜尋並格式化為 LLM 可用的上下文"""
        result = self.search(query, categories=categories, max_results=max_results)

        if not result["success"]:
            return f"[網路搜尋失敗: {result['error']}]"

        if not result["results"]:
            return f"[網路搜尋無結果: {query}]"

        context = f"### 網路搜尋結果 ({categories})：{query}\n\n"

        for i, r in enumerate(result["results"], 1):
            cred_label = self._get_credibility_label(r.get("credibility_score", 50))
            context += f"**{i}. {r['title']}** {cred_label}\n"
            context += f"   來源: {r['url']}\n"

            # 時效警告
            if r.get("publish_date"):
                try:
                    pub_date = datetime.fromisoformat(r["publish_date"]) if isinstance(r["publish_date"], str) else r["publish_date"]
                    age = datetime.now() - pub_date
                    if age > timedelta(days=1095):
                        context += f"   ⚠️ 資料日期: {pub_date.strftime('%Y-%m-%d')} (超過3年)\n"
                    elif age > timedelta(days=365):
                        context += f"   📅 資料日期: {pub_date.strftime('%Y-%m-%d')} (超過1年)\n"
                except Exception:
                    pass

            if r["content"]:
                context += f"   > {r['content']}\n"
            context += "\n"

        return context

    def _get_credibility_label(self, score: int) -> str:
        if score >= 90:
            return "🟢"
        elif score >= 70:
            return "🟡"
        else:
            return "🔴"

    # ==========================================
    # 增強型搜尋入口
    # ==========================================
    def enhanced_search_for_context(
        self,
        query: str,
        use_multi_source: bool = True,
        use_cache: bool = True,
        expand_keywords: bool = False,
        save_snapshots: bool = False,
        llm_service=None,
        provider: str = None,
        model_name: str = None,
        local_url: str = None,
    ) -> dict[str, Any]:
        """
        增強型搜尋入口 - 整合所有增強功能

        Returns:
            {
                "context": str,           # LLM 可用的上下文
                "results": List[Dict],    # 詳細結果
                "citations": List[str],   # 引用列表
                "summary": str,           # 結果摘要
                "sources_searched": List[str],
                "from_cache": bool
            }
        """
        # 關鍵字擴展
        queries = [query]
        if expand_keywords and llm_service:
            queries = self.expand_keywords(query, llm_service, provider, model_name, local_url)
            logger.info(f"Expanded keywords: {queries}")

        all_results = []
        sources_searched = []
        from_cache = False

        # 搜尋
        for q in queries[:3]:  # 最多 3 個關鍵字
            if use_multi_source:
                result = self.multi_source_search(q, max_results_per_source=2)
                sources_searched = result.get("sources_searched", [])
            elif use_cache:
                result = self.search_with_cache(q)
                from_cache = result.get("from_cache", False)
            else:
                result = self.search(q)

            if result["success"]:
                all_results.extend(result["results"])

        # 去重
        seen_urls = set()
        unique_results = []
        for r in all_results:
            if r["url"] not in seen_urls:
                seen_urls.add(r["url"])
                unique_results.append(r)

        # 按可信度排序
        unique_results.sort(key=lambda x: x.get("credibility_score", 50), reverse=True)
        unique_results = unique_results[:8]  # 最多 8 個結果

        # 保存快照
        if save_snapshots:
            for r in unique_results:
                self.save_snapshot(r["url"], r.get("content", ""), r.get("title", ""))

        # 生成引用
        citations = [self.format_citation(r) for r in unique_results]

        # 生成上下文
        context = f"### 網路搜尋結果：{query}\n\n"
        for i, r in enumerate(unique_results, 1):
            cred_label = self._get_credibility_label(r.get("credibility_score", 50))
            context += f"**{i}. {r['title']}** {cred_label}\n"
            context += f"   來源: {r['url']}\n"
            if r.get("content"):
                context += f"   > {r['content']}\n"
            context += "\n"

        # 生成摘要
        summary = ""
        if llm_service and unique_results:
            summary = self.summarize_results(unique_results, llm_service, provider, model_name, local_url)

        return {
            "context": context,
            "results": unique_results,
            "citations": citations,
            "summary": summary,
            "sources_searched": sources_searched,
            "from_cache": from_cache,
            "query": query,
            "expanded_queries": queries,
        }


# 全域實例
searxng_service = SearXNGService()
