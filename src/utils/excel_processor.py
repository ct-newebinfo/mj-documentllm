import pandas as pd
import openpyxl
from openpyxl.utils import range_boundaries
import os
import io
from src.utils import logging

logger = logging.logger

def smart_read_excel(file_path_or_obj, header_rows=1, sheet_name=0, unmerge=True):
    """
    Enhanced Excel reader that handles merged cells and multi-row headers.
    
    Args:
        file_path_or_obj: Path to file or file-like object.
        header_rows: Number of rows that represent the header (for multi-level headers).
        sheet_name: Index or name of the sheet to read.
        unmerge: Whether to unmerge cells and fill values.
        
    Returns:
        pd.DataFrame: Cleaned dataframe.
    """
    try:
        # Load workbook using openpyxl
        if isinstance(file_path_or_obj, (str, os.PathLike)):
            wb = openpyxl.load_workbook(file_path_or_obj, data_only=True)
        else:
            # Assume it's a file-like object
            wb = openpyxl.load_workbook(io.BytesIO(file_path_or_obj.read()) if hasattr(file_path_or_obj, 'read') else file_path_or_obj, data_only=True)
            
        if isinstance(sheet_name, int):
            sheet = wb.worksheets[sheet_name]
        else:
            sheet = wb[sheet_name]
            
        if unmerge:
            # 1. Handle merged cells
            merged_cells_ranges = list(sheet.merged_cells.ranges)
            for merged_range in merged_cells_ranges:
                min_col, min_row, max_col, max_row = merged_range.bounds
                top_left_value = sheet.cell(row=min_row, column=min_col).value
                
                sheet.unmerge_cells(str(merged_range))
                
                for r in range(min_row, max_row + 1):
                    for c in range(min_col, max_col + 1):
                        sheet.cell(row=r, column=c).value = top_left_value
        
        # 2. Extract all values
        data = []
        for row in sheet.iter_rows(values_only=True):
            data.append(list(row))
            
        if not data:
            return pd.DataFrame()
            
        # 3. Handle multi-row headers
        if header_rows > 1:
            header_data = data[:header_rows]
            body_data = data[header_rows:]
            
            # Flatten header
            flat_headers = []
            num_cols = len(header_data[0])
            
            for col_idx in range(num_cols):
                parts = []
                for row_idx in range(header_rows):
                    val = header_data[row_idx][col_idx]
                    if val is not None and str(val).strip():
                        parts.append(str(val).strip())
                
                # Join with underscore, avoid duplicates if parent and child are same
                header_name = ""
                seen_parts = []
                for p in parts:
                    if p not in seen_parts:
                        seen_parts.append(p)
                
                header_name = "_".join(seen_parts)
                if not header_name:
                    header_name = f"Column_{col_idx+1}"
                flat_headers.append(header_name)
                
            df = pd.DataFrame(body_data, columns=flat_headers)
        else:
            # Standard single row header or no header
            df = pd.DataFrame(data[1:], columns=data[0])
            
        # Clean up column names (replace None or empty with placeholders)
        df.columns = [str(c) if c is not None else f"Unnamed_{i}" for i, c in enumerate(df.columns)]
        
        # Strip whitespace from column names
        df.columns = [c.strip() for c in df.columns]
        
        # Fix duplicate column names by adding suffixes
        cols = df.columns.tolist()
        seen = {}
        for i, col in enumerate(cols):
            if col in seen:
                seen[col] += 1
                cols[i] = f"{col}_{seen[col]}"
            else:
                seen[col] = 0
        df.columns = cols
        
        # Drop completely empty rows and columns
        df = df.dropna(how='all').dropna(axis=1, how='all')
        
        return df

    except Exception as e:
        logger.error(f"Error in smart_read_excel: {e}")
        # Fallback to standard pandas read if openpyxl fails
        try:
            return pd.read_excel(file_path_or_obj, header=list(range(header_rows)) if header_rows > 1 else 0)
        except:
            return pd.DataFrame()
