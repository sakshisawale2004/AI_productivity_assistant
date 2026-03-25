from datetime import datetime
import re

def normalize_date(date_str: str) -> str:
    """Normalizes various date formats to YYYY-MM-DD."""
    if not date_str:
        return ""
    
    # Try common formats
    formats = ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%B %d, %Y"]
    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
            
    # If no match, return as is (or handle further logic)
    return date_str
