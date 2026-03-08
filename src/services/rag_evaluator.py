"""
RAG Evaluator - RAG 系統評估器
使用 RAGAS 框架評估 RAG 系統的有效性
"""

import logging
from typing import Dict, List, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

class RAGEvaluator:
    def __init__(self):
        """初始化 RAG 評估器"""
        self._initialized = False
        self.metrics = None
    
    def _lazy_init(self):
        """延遲初始化 RAGAS"""
        if self._initialized:
            return True
        
        try:
            from ragas import evaluate
            from ragas.metrics import (
                faithfulness,
                answer_relevancy,
                context_precision,
                context_recall
            )
            
            self.evaluate = evaluate
            self.metrics = {
                'faithfulness': faithfulness,
                'answer_relevancy': answer_relevancy,
                'context_precision': context_precision,
                'context_recall': context_recall
            }
            
            self._initialized = True
            logger.info("RAGAS evaluator initialized successfully")
            return True
            
        except ImportError as e:
            logger.error(f"RAGAS not installed: {e}")
            logger.error("Please install: pip install ragas")
            return False
        except Exception as e:
            logger.error(f"RAGAS init failed: {e}")
            return False
    
    def evaluate_single(
        self,
        question: str,
        answer: str,
        contexts: List[str],
        ground_truth: Optional[str] = None,
        selected_metrics: Optional[List[str]] = None,
        openai_api_key: Optional[str] = None
    ) -> Optional[Dict]:
        """
        評估單個查詢
        
        Args:
            question: 用戶問題
            answer: RAG 生成的答案
            contexts: 檢索到的上下文列表
            ground_truth: 標準答案 (可選)
            selected_metrics: 要使用的指標列表 (可選)
        
        Returns:
            評估結果字典或 None
        """
        if not self._lazy_init():
            return None
        
        try:
            # 準備數據
            data = {
                'question': [question],
                'answer': [answer],
                'contexts': [contexts]
            }
            
            if ground_truth:
                data['ground_truth'] = [ground_truth]
            
            # 選擇指標
            if selected_metrics:
                metrics = [self.metrics[m] for m in selected_metrics if m in self.metrics]
            else:
                # 默認使用 faithfulness 和 answer_relevancy (不需要 ground_truth)
                metrics = [self.metrics['faithfulness'], self.metrics['answer_relevancy']]
            
            logger.info(f"Starting evaluation with metrics: {[str(m) for m in metrics]}")
            logger.info(f"Question: {question[:100]}...")
            logger.info(f"Answer: {answer[:100]}...")
            logger.info(f"Contexts count: {len(contexts)}")
            
            # 執行評估
            from datasets import Dataset
            dataset = Dataset.from_dict(data)
            
            logger.info("Calling RAGAS evaluate...")
            result = self.evaluate(dataset, metrics=metrics)
            logger.info(f"Evaluation completed: {result}")
            
            # 轉換為字典
            scores = {
                metric: float(result[metric]) 
                for metric in result.keys() 
                if metric != 'question' and metric != 'answer'
            }
            
            logger.info(f"Evaluation completed successfully: {scores}")
            return scores
            
        except ImportError as e:
            logger.error(f"Import error during evaluation: {e}", exc_info=True)
            return None
        except Exception as e:
            logger.error(f"Evaluation failed: {e}", exc_info=True)
            logger.error(f"Error type: {type(e).__name__}")
            logger.error(f"Error details: {str(e)}")
            return None
    
    def batch_evaluate(
        self,
        test_cases: List[Dict],
        selected_metrics: Optional[List[str]] = None
    ) -> Optional[Dict]:
        """
        批次評估多個查詢
        
        Args:
            test_cases: 測試案例列表,每個包含 question, answer, contexts
            selected_metrics: 要使用的指標列表
        
        Returns:
            平均評估結果或 None
        """
        if not self._lazy_init():
            return None
        
        try:
            # 準備批次數據
            data = {
                'question': [case['question'] for case in test_cases],
                'answer': [case['answer'] for case in test_cases],
                'contexts': [case['contexts'] for case in test_cases]
            }
            
            # 如果有 ground_truth
            if all('ground_truth' in case for case in test_cases):
                data['ground_truth'] = [case['ground_truth'] for case in test_cases]
            
            # 選擇指標
            if selected_metrics:
                metrics = [self.metrics[m] for m in selected_metrics if m in self.metrics]
            else:
                metrics = [self.metrics['faithfulness'], self.metrics['answer_relevancy']]
            
            # 執行評估
            from datasets import Dataset
            dataset = Dataset.from_dict(data)
            result = self.evaluate(dataset, metrics=metrics)
            
            # 計算平均分數
            scores = {
                metric: float(result[metric]) 
                for metric in result.keys() 
                if metric != 'question' and metric != 'answer'
            }
            
            logger.info(f"Batch evaluation completed: {scores}")
            return scores
            
        except Exception as e:
            logger.error(f"Batch evaluation failed: {e}", exc_info=True)
            return None
    
    def get_available_metrics(self) -> List[str]:
        """獲取可用的評估指標"""
        if not self._lazy_init():
            return []
        return list(self.metrics.keys())
    
    def get_metric_description(self, metric_name: str) -> str:
        """獲取指標描述"""
        descriptions = {
            'faithfulness': '忠實度 - 答案是否基於檢索到的上下文 (防止幻覺)',
            'answer_relevancy': '答案相關性 - 答案與問題的相關程度',
            'context_precision': '上下文精確度 - 檢索到的上下文中有用資訊的比例',
            'context_recall': '上下文召回率 - 是否檢索到所有必要資訊'
        }
        return descriptions.get(metric_name, '未知指標')

# Singleton
rag_evaluator = RAGEvaluator()
