"""상권 분석 핵심 로직. UI·배포 방식과 무관하게 함수로만 노출한다."""
from .data import DataError
from .data import validate as validate_data
from .tools import analyze_region, compare_regions, create_report, data_status, get_risk_notes, search_regions

__all__ = ["validate_data", "DataError", "data_status", "search_regions", "analyze_region", "compare_regions", "get_risk_notes", "create_report"]
