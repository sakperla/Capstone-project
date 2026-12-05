from datetime import datetime
from ipaddress import IPv4Address
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


DeviceType = Literal["router", "switch", "server"]
DeviceStatus = Literal["online", "offline"]


class DeviceCreate(BaseModel):
	model_config = ConfigDict(
		json_schema_extra={
			"examples": [
				{
					"device_id": "router-01",
					"name": "Main router",
					"device_type": "router",
					"ip_address": "192.168.1.10",
					"status": "online",
				}
			]
		}
	)

	device_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
	name: str = Field(max_length=128)
	device_type: DeviceType
	ip_address: IPv4Address
	status: DeviceStatus = "online"

	@field_validator("name")
	@classmethod
	def validate_name(cls, value: str) -> str:
		if not value.strip():
			raise ValueError("Device name must not be blank")
		return value


class DeviceResponse(BaseModel):
	device_id: str
	name: str
	device_type: DeviceType
	ip_address: IPv4Address
	status: DeviceStatus


class DeviceSummary(BaseModel):
	total_devices: int
	online_count: int
	offline_count: int
	device_types: list[DeviceType]


class StatusUpdate(BaseModel):
	model_config = ConfigDict(json_schema_extra={"examples": [{"status": "offline"}]})

	status: DeviceStatus


class AlertResponse(BaseModel):
	device_id: str
	message: str
	timestamp: datetime


class HealthResponse(BaseModel):
	status: Literal["ok"]


class DeviceTypeStatusCount(BaseModel):
	device_type: DeviceType
	status: DeviceStatus
	count: int


class DeviceAlertCount(BaseModel):
	device_id: str
	alert_count: int


class DeviceAnalytics(BaseModel):
	total_devices: int
	online_devices: int
	offline_devices: int
	online_network_devices: int
	counts_by_type_and_status: list[DeviceTypeStatusCount]
	total_alerts: int
	alert_counts_per_device: list[DeviceAlertCount]
	repeated_alert_devices: list[DeviceAlertCount]
	latest_alerts: list[AlertResponse]
