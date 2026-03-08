import pandas as pd
import numpy as np
import re
import os
from typing import List, Dict, Any, Optional, Tuple
import openpyxl
from src.utils import logging

logger = logging.logger


class ExcelUtils:
    @staticmethod
    def parse_number(val: Any) -> float:
        """
        Improved number parsing following the JS validator logic.
        Handles commas, currency symbols, and accounting parentheses.
        """
        if pd.isna(val) or val == '':
            return 0.0
        if isinstance(val, (int, float)):
            return float(val) if not np.isnan(val) else 0.0
        
        s = str(val).strip()
        if not s:
            return 0.0
        
        # JS logic: if contains letters or CJK, skip as non-numeric
        if re.search(r'[a-zA-Z\u4e00-\u9fa5]', s):
            return 0.0
            
        # Clean standard formatting
        clean_s = s.replace(',', '').replace('$', '').replace(' ', '').replace('，', '')
        
        # Handle (123) -> -123
        if clean_s.startswith('(') and clean_s.endswith(')'):
            clean_s = '-' + clean_s[1:-1]
        
        try:
            return float(clean_s)
        except ValueError:
            return 0.0

    @staticmethod
    def get_sheet_data_with_merged_cells(file_path: str, sheet_name: str) -> List[List[Any]]:
        """
        Reads an Excel sheet and fills merged cells with the value from the top-left cell.
        Mirroring the unmergeAndFill logic from JS.
        """
        wb = openpyxl.load_workbook(file_path, data_only=True)
        ws = wb[sheet_name]
        
        # Get dimensions
        max_row = ws.max_row
        max_col = ws.max_column
        
        # Initialize grid
        grid = [[None for _ in range(max_col)] for _ in range(max_row)]
        
        # Fill standard values
        for r in range(1, max_row + 1):
            for c in range(1, max_col + 1):
                grid[r-1][c-1] = ws.cell(row=r, column=c).value
                
        # Fill merged cells
        for merged_range in ws.merged_cells.ranges:
            min_col, min_row, max_col_range, max_row_range = merged_range.bounds
            top_left_value = ws.cell(row=min_row, column=min_col).value
            for r in range(min_row, max_row_range + 1):
                for c in range(min_col, max_col_range + 1):
                    grid[r-1][c-1] = top_left_value
                    
        return grid

    @staticmethod
    def count_leading_spaces(s: Any) -> int:
        """Count leading spaces for indentation detection."""
        if not s or not isinstance(s, str):
            return 0
        return len(s) - len(s.lstrip())

class ExcelMergeEngine:
    DEFAULT_TEMPLATES = {
        'op_income': { 
            'name': '作業基金 - 收支餘絀表',
            'range': 'A4:I38', 
            'headerRows': 2, 
            'keyName': '科目', 
            'excludeKeywords': ['%', '增減']
        },
        'special_cash': { 
            'name': '特別收入基金 - 現金流量表',
            'range': 'A4:E48', 
            'headerRows': 2, 
            'keyName': '項目', 
            'excludeKeywords': ['小計']
        },
        'op_cash': { 
            'name': '作業基金 - 現金流量表',
            'range': 'A4:E49', 
            'headerRows': 2, 
            'keyName': '科目', 
            'excludeKeywords': ['小計']
        },
        'op_surplus': { 
            'name': '作業基金 - 餘絀撥補表',
            'range': 'A4:G29', 
            'headerRows': 2, 
            'keyName': '科目', 
            'excludeKeywords': ['%', '增減']
        }
    }

    FUND_DETAILS_MAP = {
        '行政院國家發展基金': { '業別': '投融資、開發及住宅業務', '主管別': '行政院' }, 
        '營建建設基金': { '業別': '投融資、開發及住宅業務', '主管別': '內政部' }, 
        '實施平均地權基金': { '業別': '投融資、開發及住宅業務', '主管別': '內政部' }, 
        '國軍生產及服務作業基金': { '業別': '醫療服務', '主管別': '國防部' }, 
        '國軍老舊眷村改建基金': { '業別': '產銷業務', '主管別': '國防部' }, 
        '國防醫學大學軍事教育基金': { '業別': '教育文化服務', '主管別': '國防部' }, 
        '國立大學校院校務基金': { '業別': '教育文化服務', '主管別': '教育部' }, 
        '國立臺灣大學附設醫院作業基金': { '業別': '醫療服務', '主管別': '教育部' }, 
        '國立成功大學附設醫院作業基金': { '業別': '醫療服務', '主管別': '教育部' }, 
        '國立陽明交通大學附設醫院作業基金': { '業別': '醫療服務', '主管別': '教育部' }, 
        '教育部所屬機構作業基金': { '業別': '教育文化服務', '主管別': '教育部' }, 
        '國立高級中等學校校務基金': { '業別': '教育文化服務', '主管別': '教育部' }, 
        '法務部矯正機關作業基金': { '業別': '產銷業務', '主管別': '法務部' }, 
        '經濟作業基金': { '業別': '公共建設及設施', '主管別': '經濟部' }, 
        '水資源作業基金': { '業別': '產銷業務', '主管別': '經濟部' }, 
        '交通作業基金': { '業別': '公共建設及設施', '主管別': '交通部' }, 
        '國軍退除役官兵安置基金': { '業別': '產銷業務', '主管別': '退輔會' }, 
        '榮民醫療作業基金': { '業別': '醫療服務', '主管別': '退輔會' }, 
        '科學園區管理局作業基金': { '業別': '公共建設及設施', '主管別': '國科會' }, 
        '農業作業基金': { '業別': '產銷業務', '主管部': '農業部' }, 
        '農田水利事業作業基金': { '業別': '公共建設及設施', '主管部': '農業部' }, 
        '勞工保險局作業基金': { '業別': '社會保險', '主管部': '勞動部' }, 
        '醫療藥品基金': { '業別': '醫療服務', '主管別': '衛生福利部' }, 
        '管制藥品製藥工廠作業基金': { '業別': '產銷業務', '主管別': '衛生福利部' }, 
        '全民健康保險基金': { '業別': '社會保險', '主管別': '衛生福利部' }, 
        '國民年金保險基金': { '業別': '社會保險', '主管別': '衛生福利部' }, 
        '國立文化機構作業基金': { '業別': '教育文化服務', '主管部': '文化部' }, 
        '故宮文物藝術發展基金': { '業別': '產銷業務', '主管部': '國立故宮博物院' }, 
        '原住民族綜合發展基金': { '業別': '其他', '主管別': '原民會' }, 
        '考選業務基金': { '業別': '其他', '主管別': '考試院考選部' }
    }

    def __init__(self):
        self.all_files_data = []
        self.summary_df = None

    def find_fund_info(self, name: str) -> Dict[str, str]:
        """Finds metadata for a fund based on its name."""
        if not name: return {'業別': '-', '主管別': '-'}
        clean_name = name.replace(' ', '').replace('_', '')
        for k, info in self.FUND_DETAILS_MAP.items():
            if clean_name in k or k in clean_name:
                return info
        return {'業別': '-', '主管別': '-'}

    def process_merge(self, files: List[Tuple[str, str]], range_str: str, header_rows: int, key_col_idx: int, val_col_indices: List[int], is_transpose: bool = False, transpose_key_idx: int = None):
        """
        Main merge logic corresponding to processData in scripts.js.
        files: List of (file_path, sheet_name)
        """
        combined_rows = []
        
        for file_path, sheet_name in files:
            grid = ExcelUtils.get_sheet_data_with_merged_cells(file_path, sheet_name)
            
            # Parse range (e.g., A4:I38)
            # Simplification: Assume range is correct for now or use openpyxl range coords
            # For brevity, let's assume we pass row/col offsets directly or parse them
            # Let's use openpyxl string to row/col util if needed
            from openpyxl.utils import range_boundaries
            min_col, min_row, max_col, max_row = range_boundaries(range_str)
            
            # Extract headers to get column names
            header_range_data = [grid[r-1][min_col-1:max_col] for r in range(min_row, min_row + header_rows)]
            
            # Combine multi-row headers
            headers = []
            for c in range(max_col - min_col + 1):
                h_parts = [str(header_range_data[r][c] or "").strip() for r in range(header_rows)]
                headers.append("".join([p for p in h_parts if p]))
            
            # Data rows start after headers
            data_start_row = min_row + header_rows
            data_grid = [grid[r-1][min_col-1:max_col] for r in range(data_start_row, max_row + 1)]
            
            source_name = file_path.split('/')[-1].split('.')[0]
            fund_info = self.find_fund_info(source_name)
            
            if is_transpose and transpose_key_idx is not None:
                # Transpose logic: TransposeKey (e.g., Year) becomes columns
                # This is a bit complex in standard merge. 
                # In scripts.js, it creates one row per original column as a 'key'.
                pass # TODO: Implement if needed for complex cases
            else:
                # Standard merge
                for r_data in data_grid:
                    key_val = str(r_data[key_col_idx] or "").strip()
                    if not key_val: continue
                    
                    row_dict = {
                        '來源': source_name,
                        '主管別': fund_info.get('主管別', '-'),
                        '業別': fund_info.get('業別', '-'),
                        '項目': key_val
                    }
                    
                    for v_idx in val_col_indices:
                        col_name = headers[v_idx]
                        row_dict[col_name] = ExcelUtils.parse_number(r_data[v_idx])
                    
                    combined_rows.append(row_dict)
                    
        df = pd.DataFrame(combined_rows)
        if not df.empty:
            # Group by '項目' and sum numeric columns
            self.summary_df = df.groupby('項目').sum(numeric_only=True).reset_index()
            # Sort if template has sort rules (omitted for brevity, can be added later)
            
        return df, self.summary_df

    def process_with_template(self, files: List[Tuple[str, str]], template_key: str):
        """High-level method to process merge using a specific template."""
        if template_key not in self.DEFAULT_TEMPLATES:
            raise ValueError(f"Template {template_key} not found.")
            
        tmpl = self.DEFAULT_TEMPLATES[template_key]
        range_str = tmpl['range']
        header_rows = tmpl['headerRows']
        key_name = tmpl['keyName']
        
        # We need to find key_col_idx based on key_name across files
        # For simplicity, look at the first file to determine indices
        first_file, first_sheet = files[0]
        grid = ExcelUtils.get_sheet_data_with_merged_cells(first_file, first_sheet)
        
        from openpyxl.utils import range_boundaries
        min_col, min_row, max_col, max_row = range_boundaries(range_str)
        
        header_range_data = [grid[r-1][min_col-1:max_col] for r in range(min_row, min_row + header_rows)]
        headers = []
        for c in range(max_col - min_col + 1):
            h_parts = [str(header_range_data[r][c] or "").strip() for r in range(header_rows)]
            headers.append("".join([p for p in h_parts if p]))
            
        key_col_idx = -1
        for i, h in enumerate(headers):
            if key_name in h:
                key_col_idx = i
                break
        
        if key_col_idx == -1:
            key_col_idx = 0 # Fallback to first column
            
        val_col_indices = [i for i, h in enumerate(headers) if i != key_col_idx and h]
        
        return self.process_merge(files, range_str, header_rows, key_col_idx, val_col_indices)

class ExcelValidator:
    def __init__(self, grid: List[List[Any]], h_row_idx: int, start_col: int, end_col: Optional[int] = None, end_row: Optional[int] = None):
        self.grid = grid
        self.h_row_idx = h_row_idx
        self.start_col = start_col
        self.end_col = end_col if end_col else len(grid[0])
        self.end_row = end_row if end_row else len(grid)
        self.errors = {} # (r, c) -> error_msg
        self.corrections = {} # (r, c) -> corrected_val
        self.headers = grid[h_row_idx] if h_row_idx < len(grid) else []

    def run_by_mode(self, mode_name: str, kw_trigger: str, kw_exclude: str, sum_direction: str, name_col_idx: int = 0):
        """High-level method to run validation based on mode name."""
        trigger_kws = [k.strip() for k in kw_trigger.split(',')]
        exclude_kws = [k.strip() for k in kw_exclude.split(',')]
        
        if "關鍵字分組" in mode_name and "縱向" in mode_name:
            self.validate_vertical_group(name_col_idx, trigger_kws, exclude_kws, sum_direction)
        elif "關鍵字分組" in mode_name and "橫向" in mode_name:
            self.validate_horizontal_group(trigger_kws, exclude_kws)
        elif "縮排分層" in mode_name:
            self.validate_vertical_indent(name_col_idx)
        # Manual modes would require specific indices from the UI

    def _add_error(self, r: int, c: int, calculated: float, current: float):
        if abs(calculated - current) > 1.0:
            self.errors[(r, c)] = f"應為 {calculated:,.0f} (差 {current - calculated:,.0f})"
            self.corrections[(r, c)] = calculated

    def validate_vertical_group(self, name_col_idx: int, trigger_kws: List[str], exclude_kws: List[str], sum_direction: str = 'top'):
        """Vertical (Keyword Grouping) validation logic."""
        for c in range(self.start_col, self.end_col):
            if c == name_col_idx: continue
            
            temp_sum = 0.0
            pending_check = None
            
            for r in range(self.h_row_idx + 1, self.end_row):
                row_data = self.grid[r]
                name = str(row_data[name_col_idx] or "")
                val = ExcelUtils.parse_number(row_data[c])
                
                is_trigger = any(kw in name for kw in trigger_kws)
                is_exclude = any(kw in name for kw in exclude_kws)
                
                if is_exclude: continue
                
                if is_trigger:
                    if sum_direction == 'bottom':
                        self._add_error(r, c, temp_sum, val)
                        temp_sum = 0.0
                    else:
                        if pending_check is not None:
                            self._add_error(pending_check['row'], c, temp_sum, pending_check['target'])
                        temp_sum = 0.0
                        pending_check = {'row': r, 'target': val}
                else:
                    temp_sum += val
                    
            if sum_direction == 'top' and pending_check is not None:
                self._add_error(pending_check['row'], c, temp_sum, pending_check['target'])

    def validate_horizontal_group(self, trigger_kws: List[str], exclude_kws: List[str]):
        """Horizontal (Keyword Grouping) validation logic."""
        for r in range(self.h_row_idx + 1, self.end_row):
            temp_sum = 0.0
            for c in range(self.start_col, self.end_col):
                h_name = str(self.headers[c] or "")
                val = ExcelUtils.parse_number(self.grid[r][c])
                
                if any(kw in h_name for kw in trigger_kws):
                    self._add_error(r, c, temp_sum, val)
                    temp_sum = 0.0
                elif not any(kw in h_name for kw in exclude_kws):
                    temp_sum += val

    def validate_vertical_indent(self, name_col_idx: int):
        """Vertical (Indentation/Hierarchy) validation logic."""
        row_levels = {}
        for r in range(self.h_row_idx + 1, self.end_row):
            row_levels[r] = ExcelUtils.count_leading_spaces(self.grid[r][name_col_idx])
            
        for c in range(self.start_col, self.end_col):
            if c == name_col_idx: continue
            for r in range(self.h_row_idx + 1, self.end_row - 1):
                if row_levels.get(r+1, 0) > row_levels[r]:
                    target_level = row_levels[r+1]
                    children_sum = 0.0
                    has_child = False
                    for k in range(r + 1, self.end_row):
                        if row_levels[k] <= row_levels[r]: break
                        if row_levels[k] == target_level:
                            v = ExcelUtils.parse_number(self.grid[k][c])
                            children_sum += v
                            has_child = True
                    
                    if has_child:
                        target_val = ExcelUtils.parse_number(self.grid[r][c])
                        self._add_error(r, c, children_sum, target_val)

    def validate_manual_horizontal(self, input_indices: List[int], target_idx: int, signs: Dict[int, int]):
        """Manual Horizontal (A+B=C) validation logic."""
        for r in range(self.h_row_idx + 1, self.end_row):
            target_val = ExcelUtils.parse_number(self.grid[r][target_idx])
            total_sum = 0.0
            for i in input_indices:
                v = ExcelUtils.parse_number(self.grid[r][i])
                total_sum += v * signs.get(i, 1)
            self._add_error(r, target_idx, total_sum, target_val)

    def validate_manual_vertical(self, input_indices: List[int], target_idx: int, signs: Dict[int, int]):
        """Manual Vertical (A+B=C) validation logic."""
        for c in range(self.start_col, self.end_col):
            target_val = ExcelUtils.parse_number(self.grid[target_idx][c])
            total_sum = 0.0
            for i in input_indices:
                v = ExcelUtils.parse_number(self.grid[i][c])
                total_sum += v * signs.get(i, 1)
            self._add_error(target_idx, c, total_sum, target_val)

    def get_error_summary(self) -> List[Dict]:
        """將錯誤轉為 AI 可讀的結構化格式"""
        result = []
        for (r, c), msg in self.errors.items():
            row_name = str(self.grid[r][0]) if r < len(self.grid) and self.grid[r] else f"Row {r+1}"
            col_name = str(self.headers[c]) if c < len(self.headers) else f"Col {c+1}"
            result.append({
                "row": r,
                "col": c,
                "row_name": row_name,
                "col_name": col_name,
                "error": msg,
                "correction": self.corrections.get((r, c))
            })
        return result


class ExcelAIAnalyzer:
    """
    AI-powered Excel analysis helper.
    Integrates LLM capabilities for smart detection and diagnosis.
    """
    
    def __init__(self, llm_service):
        """
        Initialize with LLM service.
        
        Args:
            llm_service: Instance of LLMService from llm.py
        """
        self.llm = llm_service
    
    def _get_llm_params(self, provider: str, model_name: str, local_url: str) -> dict:
        """Helper to build LLM parameters."""
        return {
            "provider": provider,
            "model_name": model_name,
            "local_url": local_url
        }
    
    def grid_to_markdown(self, grid: List[List[Any]], max_rows: int = 50) -> str:
        """Convert grid data to Markdown table for LLM consumption."""
        if not grid:
            return ""
        
        lines = []
        for i, row in enumerate(grid[:max_rows]):
            if row:
                line = f"| {i+1} | " + " | ".join([str(c)[:30] if c else "" for c in row]) + " |"
                lines.append(line)
        
        if len(grid) > max_rows:
            lines.append(f"... (共 {len(grid)} 列，僅顯示前 {max_rows} 列)")
        
        return "\n".join(lines)
    
    def smart_detect_range(self, file_path: str, sheet_name: str, provider: str = "Local (LM Studio)", 
                           model_name: str = "qwen3-vl-8b-instruct", local_url: str = "http://localhost:1234/v1") -> Dict:
        """
        智慧偵測表格範圍
        
        Returns:
            Dict with keys: header_row, data_start, data_end, key_column, value_columns
        """
        import json
        import time
        
        logger.info(f"AI Range Detection | File: {os.path.basename(file_path)} | Sheet: {sheet_name}")
        start_time = time.time()
        
        # Get grid data
        grid = ExcelUtils.get_sheet_data_with_merged_cells(file_path, sheet_name)
        preview_md = self.grid_to_markdown(grid, max_rows=50)
        
        logger.debug(f"Grid size: {len(grid)} rows")
        
        # Call LLM
        result = self.llm.ai_detect_table_range(preview_md, provider, model_name, local_url)
        
        # Parse JSON response
        try:
            # Try to extract JSON from response
            json_match = re.search(r'\{[^{}]*\}', result)
            if json_match:
                parsed = json.loads(json_match.group())
                elapsed = time.time() - start_time
                logger.info(f"AI Range Detection Success | Time: {elapsed:.2f}s | Range: header={parsed.get('header_row')}, data={parsed.get('data_start')}-{parsed.get('data_end')}")
                return parsed
        except (json.JSONDecodeError, AttributeError) as e:
            elapsed = time.time() - start_time
            logger.error(f"AI Range Detection JSON Parse Error | Time: {elapsed:.2f}s | Error: {str(e)}")
            logger.debug(f"Raw LLM response: {result[:500]}...")
        
        # Fallback to default
        logger.warning("AI Range Detection fallback to defaults")
        return {
            "header_row": 1,
            "data_start": 2,
            "data_end": len(grid),
            "key_column": 0,
            "value_columns": list(range(1, min(5, len(grid[0]) if grid else 5)))
        }
    
    def smart_detect_keywords(self, grid: List[List[Any]], header_row_idx: int, name_col_idx: int = 0,
                              intent: str = "找出小計和合計行",
                              provider: str = "Local (LM Studio)", model_name: str = "qwen3-vl-8b-instruct", 
                              local_url: str = "http://localhost:1234/v1") -> Tuple[List[str], List[str]]:
        """
        智慧偵測觸發/排除關鍵字
        
        Returns:
            Tuple of (trigger_keywords, exclude_keywords)
        """
        import json
        import time
        
        logger.info(f"AI Keyword Detection | Intent: {intent}")
        start_time = time.time()
        
        # Extract headers and item names
        headers = [str(h) if h else "" for h in grid[header_row_idx]] if header_row_idx < len(grid) else []
        item_names = [str(row[name_col_idx]) if row and len(row) > name_col_idx and row[name_col_idx] else "" 
                      for row in grid[header_row_idx+1:] if row]
        
        logger.debug(f"Headers: {headers[:10]}...")
        logger.debug(f"Item names sample: {item_names[:10]}...")
        
        # Call LLM
        result = self.llm.ai_find_semantic_keywords(headers, item_names, intent, provider, model_name, local_url)
        
        # Parse JSON response
        try:
            json_match = re.search(r'\{[^{}]*\}', result, re.DOTALL)
            if json_match:
                parsed = json.loads(json_match.group())
                trigger_kws = parsed.get("trigger_keywords", ["小計", "合計"])
                exclude_kws = parsed.get("exclude_keywords", ["總計", "備註"])
                
                elapsed = time.time() - start_time
                logger.info(f"AI Keyword Detection Success | Time: {elapsed:.2f}s | Trigger: {trigger_kws} | Exclude: {exclude_kws}")
                return (trigger_kws, exclude_kws)
        except (json.JSONDecodeError, AttributeError) as e:
            elapsed = time.time() - start_time
            logger.error(f"AI Keyword Detection JSON Parse Error | Time: {elapsed:.2f}s | Error: {str(e)}")
            logger.debug(f"Raw LLM response: {result[:500]}...")
        
        # Fallback
        logger.warning("AI Keyword Detection fallback to defaults")
        return (["小計", "合計", "主管"], ["總計", "備註"])
    
    def smart_infer_formula(self, headers: List[str], sample_values: List[Any] = None,
                            provider: str = "Local (LM Studio)", model_name: str = "qwen3-vl-8b-instruct",
                            local_url: str = "http://localhost:1234/v1") -> Dict:
        """
        智慧推斷公式結構
        
        Returns:
            Dict with keys: inputs, target, signs, description, confidence
        """
        import json
        import time
        
        logger.info(f"AI Formula Inference | Headers: {headers[:5]}...")
        start_time = time.time()
        
        result = self.llm.ai_infer_formula_structure(headers, sample_values, provider, model_name, local_url)
        
        try:
            json_match = re.search(r'\{[^{}]*\}', result, re.DOTALL)
            if json_match:
                parsed = json.loads(json_match.group())
                elapsed = time.time() - start_time
                logger.info(f"AI Formula Inference Success | Time: {elapsed:.2f}s | Formula: {parsed.get('description', 'N/A')} | Confidence: {parsed.get('confidence', 0)}")
                return parsed
        except (json.JSONDecodeError, AttributeError) as e:
            elapsed = time.time() - start_time
            logger.error(f"AI Formula Inference JSON Parse Error | Time: {elapsed:.2f}s | Error: {str(e)}")
            logger.debug(f"Raw LLM response: {result[:500]}...")
        
        logger.warning("AI Formula Inference failed, returning empty result")
        return {"inputs": [], "target": -1, "signs": {}, "description": "無法推斷", "confidence": 0}
    
    def smart_match_template(self, file_path: str, sheet_name: str,
                             provider: str = "Local (LM Studio)", model_name: str = "qwen3-vl-8b-instruct",
                             local_url: str = "http://localhost:1234/v1") -> str:
        """
        智慧匹配版型
        
        Returns:
            Template key (e.g., 'op_income') or 'custom'
        """
        import time
        from llm import llm_service
        
        logger.info(f"AI Template Matching | File: {os.path.basename(file_path)} | Sheet: {sheet_name}")
        start_time = time.time()
        
        # Get templates description
        templates_desc = {k: v['name'] for k, v in ExcelMergeEngine.DEFAULT_TEMPLATES.items()}
        logger.debug(f"Available templates: {list(templates_desc.keys())}")
        
        # Get grid preview
        grid = ExcelUtils.get_sheet_data_with_merged_cells(file_path, sheet_name)
        preview_md = self.grid_to_markdown(grid, max_rows=30)
        
        result = self.llm.ai_match_template(preview_md, templates_desc, provider, model_name, local_url)
        
        elapsed = time.time() - start_time
        
        # Validate result
        if result in templates_desc:
            logger.info(f"AI Template Matching Success | Time: {elapsed:.2f}s | Matched: {result} ({templates_desc[result]})")
            return result
        
        logger.info(f"AI Template Matching | Time: {elapsed:.2f}s | No match found, using 'custom'")
        return "custom"
    
    def diagnose_errors(self, validator: 'ExcelValidator', table_context: str = "",
                        provider: str = "Local (LM Studio)", model_name: str = "qwen3-vl-8b-instruct",
                        local_url: str = "http://localhost:1234/v1") -> str:
        """
        診斷驗算錯誤
        
        Args:
            validator: ExcelValidator instance with errors
            table_context: Optional context about the table (file name, purpose, etc.)
        
        Returns:
            Markdown-formatted diagnosis report
        """
        import time
        
        errors = validator.get_error_summary()
        
        if not errors:
            logger.info("AI Error Diagnosis | No errors to diagnose")
            return "✅ 沒有發現錯誤，所有驗算均正確！"
        
        logger.info(f"AI Error Diagnosis | Error count: {len(errors)} | Context: {table_context[:100]}...")
        start_time = time.time()
        
        try:
            result = self.llm.ai_diagnose_validation_errors(errors, table_context, provider, model_name, local_url)
            elapsed = time.time() - start_time
            logger.info(f"AI Error Diagnosis Success | Time: {elapsed:.2f}s | Report length: {len(result)} chars")
            return result
        except Exception as e:
            elapsed = time.time() - start_time
            logger.error(f"AI Error Diagnosis Failed | Time: {elapsed:.2f}s | Error: {str(e)}")
            logger.exception("Full traceback:")
            return f"❌ AI 診斷失敗：{str(e)}"



