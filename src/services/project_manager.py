"""
RAG Project Manager - 專案管理器
管理多個 RAG 文件的專案組織
"""

import os
import json
import hashlib
from typing import List, Dict, Optional
from datetime import datetime
from src.utils import logging

logger = logging.logger

class ProjectManager:
    def __init__(self, projects_file: str = None):
        """初始化專案管理器"""
        from src.utils import config
        self.projects_file = projects_file or os.path.join(config.DATA_DIR, "projects.json")
        self.projects = self._load_projects()
    
    def _load_projects(self) -> List[Dict]:
        """從檔案載入專案"""
        if not os.path.exists(self.projects_file):
            return []
        
        try:
            with open(self.projects_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get('projects', [])
        except Exception as e:
            logger.error(f"Error loading projects: {e}")
            return []
    
    def _save_projects(self):
        """儲存專案到檔案"""
        try:
            # 確保目錄存在
            os.makedirs(os.path.dirname(self.projects_file), exist_ok=True)
            
            with open(self.projects_file, 'w', encoding='utf-8') as f:
                json.dump({'projects': self.projects}, f, ensure_ascii=False, indent=2)
            logger.info(f"Projects saved to {self.projects_file}")
        except Exception as e:
            logger.error(f"Error saving projects: {e}")
    
    def list_projects(self) -> List[Dict]:
        """列出所有專案"""
        return self.projects
    
    def create_project(self, name: str, description: str = "") -> Optional[str]:
        """
        建立新專案
        
        Args:
            name: 專案名稱
            description: 專案描述
            
        Returns:
            專案 ID 或 None (如果失敗)
        """
        # 檢查名稱是否已存在
        if any(p['name'] == name for p in self.projects):
            logger.warning(f"Project with name '{name}' already exists")
            return None
        
        project_id = f"proj_{hashlib.md5(name.encode()).hexdigest()[:8]}"
        project = {
            "id": project_id,
            "name": name,
            "description": description,
            "collections": [],
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat()
        }
        
        self.projects.append(project)
        self._save_projects()
        logger.info(f"Created project: {name} (ID: {project_id})")
        return project_id
    
    def get_project(self, project_id: str) -> Optional[Dict]:
        """獲取專案資訊"""
        for proj in self.projects:
            if proj['id'] == project_id:
                return proj
        return None
    
    def update_project(self, project_id: str, name: str = None, description: str = None) -> bool:
        """更新專案資訊"""
        for proj in self.projects:
            if proj['id'] == project_id:
                if name:
                    proj['name'] = name
                if description is not None:
                    proj['description'] = description
                proj['updated_at'] = datetime.now().isoformat()
                self._save_projects()
                return True
        return False
    
    def delete_project(self, project_id: str) -> bool:
        """刪除專案"""
        for i, proj in enumerate(self.projects):
            if proj['id'] == project_id:
                del self.projects[i]
                self._save_projects()
                logger.info(f"Deleted project: {project_id}")
                return True
        return False
    
    def add_to_project(self, project_id: str, collection_name: str) -> bool:
        """添加文件到專案"""
        for proj in self.projects:
            if proj['id'] == project_id:
                if collection_name not in proj['collections']:
                    proj['collections'].append(collection_name)
                    proj['updated_at'] = datetime.now().isoformat()
                    self._save_projects()
                    logger.info(f"Added {collection_name} to project {project_id}")
                    return True
                else:
                    logger.warning(f"{collection_name} already in project {project_id}")
                    return False
        return False
    
    def remove_from_project(self, project_id: str, collection_name: str) -> bool:
        """從專案中移除文件"""
        for proj in self.projects:
            if proj['id'] == project_id:
                if collection_name in proj['collections']:
                    proj['collections'].remove(collection_name)
                    proj['updated_at'] = datetime.now().isoformat()
                    self._save_projects()
                    logger.info(f"Removed {collection_name} from project {project_id}")
                    return True
        return False
    
    def get_project_collections(self, project_id: str) -> List[str]:
        """獲取專案中的所有文件集合"""
        for proj in self.projects:
            if proj['id'] == project_id:
                return proj['collections']
        return []
    
    def get_project_stats(self, project_id: str, rag_service) -> Dict:
        """獲取專案統計資訊"""
        collections = self.get_project_collections(project_id)
        if not collections:
            return {}
        
        total_chunks = 0
        indexed_docs = rag_service.list_indexed_documents()
        
        for col_name in collections:
            doc = next((d for d in indexed_docs if d['collection_name'] == col_name), None)
            if doc:
                total_chunks += doc['count']
        
        return {
            'total_documents': len(collections),
            'total_chunks': total_chunks
        }

# Singleton
project_manager = ProjectManager()
