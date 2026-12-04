from typing import Protocol

from sqlalchemy import Float, String, and_, case, cast, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import AlertRow, DeviceRow
from app.models import AlertResponse, DeviceAlertCount, DeviceAnalytics, DeviceTypeStatusCount


class AnalyticsRepository(Protocol):
	def get_device_analytics(self) -> DeviceAnalytics: ...


def alert_time_order():
	# SQLite date functions round fractional seconds; sort them separately to retain microseconds.
	timestamp = cast(AlertRow.timestamp, String)
	offset = func.substr(timestamp, -6, 1)
	zone = case(
		(offset.in_(("+", "-")), func.substr(timestamp, -6)),
		(func.substr(timestamp, -1) == "Z", "Z"),
		else_="",
	)
	seconds = func.julianday(func.substr(timestamp, 1, 19) + zone)
	fraction = case(
		(func.substr(timestamp, 20, 1) == ".", cast(func.substr(timestamp, 20), Float)),
		else_=0.0,
	)
	return seconds.desc(), fraction.desc(), AlertRow.id.desc()


class SQLAlchemyAnalyticsRepository:
	def __init__(self, session: Session) -> None:
		self._session = session

	def get_device_analytics(self) -> DeviceAnalytics:
		counts = self._session.execute(
			select(
				func.count(DeviceRow.device_id),
				func.count(case((DeviceRow.status == "online", 1))),
				func.count(case((DeviceRow.status == "offline", 1))),
				func.count(case((
					and_(
						DeviceRow.status == "online",
						or_(DeviceRow.device_type == "router", DeviceRow.device_type == "switch"),
					),
					1,
				))),
			)
		).one()
		grouped = self._session.execute(
			select(DeviceRow.device_type, DeviceRow.status, func.count(DeviceRow.device_id))
			.group_by(DeviceRow.device_type, DeviceRow.status)
			.order_by(DeviceRow.device_type, DeviceRow.status)
		).all()

		alert_count = func.count(AlertRow.id)
		per_device = self._session.execute(
			select(DeviceRow.device_id, alert_count)
			.outerjoin(AlertRow, AlertRow.device_id == DeviceRow.device_id)
			.group_by(DeviceRow.device_id)
			.order_by(DeviceRow.device_id)
		).all()
		repeated = self._session.execute(
			select(DeviceRow.device_id, alert_count)
			.join(AlertRow, AlertRow.device_id == DeviceRow.device_id)
			.group_by(DeviceRow.device_id)
			.having(alert_count > 1)
			.order_by(alert_count.desc(), DeviceRow.device_id)
		).all()

		ranked_alerts = select(
			AlertRow.id.label("id"),
			func.row_number().over(
				partition_by=AlertRow.device_id,
				order_by=alert_time_order(),
			).label("rank"),
		).subquery()
		latest = self._session.scalars(
			select(AlertRow)
			.join(ranked_alerts, ranked_alerts.c.id == AlertRow.id)
			.join(DeviceRow, DeviceRow.device_id == AlertRow.device_id)
			.where(ranked_alerts.c.rank == 1)
			.order_by(*alert_time_order())
		).all()

		return DeviceAnalytics(
			total_devices=counts[0],
			online_devices=counts[1],
			offline_devices=counts[2],
			online_network_devices=counts[3],
			counts_by_type_and_status=[
				DeviceTypeStatusCount(device_type=device_type, status=status, count=count)
				for device_type, status, count in grouped
			],
			total_alerts=self._session.execute(select(func.count(AlertRow.id))).scalar_one(),
			alert_counts_per_device=[
				DeviceAlertCount(device_id=device_id, alert_count=count)
				for device_id, count in per_device
			],
			repeated_alert_devices=[
				DeviceAlertCount(device_id=device_id, alert_count=count)
				for device_id, count in repeated
			],
			latest_alerts=[AlertResponse.model_validate(alert, from_attributes=True) for alert in latest],
		)
