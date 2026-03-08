"""
Document Metadata Service - 管理文件的額外資訊
負責儲存與讀取文件的顯示名稱、描述、標籤等元數據。
"""
import json
import os
from src.utils import config
from src.utils import logging

logger = logging.logger

class DocumentMetadataService:
    def __init__(self):
        # 設定元數據儲存檔案的位置
        self.metadata_file = os.path.join(config.DATA_DIR, 'document_metadata.json')
        self._metadata = {}
        self._load_metadata()

    def _load_metadata(self):
        """從 JSON 載入元數據"""
        if os.path.exists(self.metadata_file):
            try:
                with open(self.metadata_file, 'r', encoding='utf-8') as f:
                    self._metadata = json.load(f)
            except Exception as e:
                logger.error(f"Failed to load metadata: {e}")
                self._metadata = {}
        else:
            self._metadata = {}

    def _save_metadata(self):
        """將元數據寫入 JSON"""
        try:
            # 確保目錄存在
            os.makedirs(os.path.dirname(self.metadata_file), exist_ok=True)
            with open(self.metadata_file, 'w', encoding='utf-8') as f:
                json.dump(self._metadata, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Failed to save metadata: {e}")

    def get_metadata(self, collection_name: str) -> dict:
        """取得指定文件的所有元數據"""
        return self._metadata.get(collection_name, {})

    def get_display_name(self, collection_name: str, fallback: str = None) -> str:
        """取得顯示名稱 (如果沒有設定，則回傳原始檔名或 fallback)"""
        meta = self.get_metadata(collection_name)
        # 優先順序: 自訂顯示名稱 > 原始檔名 > fallback > 集合名稱
        return meta.get('display_name') or meta.get('original_file_name') or fallback or collection_name

    def update_metadata(self, collection_name: str, **kwargs) -> bool:
        """
        更新元數據
        Usage: update_metadata('doc_123', display_name='年度報告', tags=['2024'])
        """
        try:
            if collection_name not in self._metadata:
                self._metadata[collection_name] = {}
            
            self._metadata[collection_name].update(kwargs)
            self._save_metadata()
            return True
        except Exception as e:
            logger.error(f"Error updating metadata: {e}")
            return False

    def delete_metadata(self, collection_name: str):
        """刪除指定文件的元數據"""
        if collection_name in self._metadata:
            del self._metadata[collection_name]
            self._save_metadata()

# Singleton 實例
document_metadata_service = DocumentMetadataService()