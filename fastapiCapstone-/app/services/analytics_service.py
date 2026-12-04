from app.models import DeviceAnalytics
from app.repositories.analytics_repository import AnalyticsRepository


class AnalyticsService:
	def __init__(self, repository: AnalyticsRepository) -> None:
		self._repository = repository

	def get_device_analytics(self) -> DeviceAnalytics:
		return self._repository.get_device_analytics()
