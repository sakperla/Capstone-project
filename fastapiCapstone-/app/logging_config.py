import logging
from logging.config import dictConfig
from typing import Any

import structlog


SENSITIVE_FIELD_NAMES = {"password", "hashed_password", "access_token", "token", "api_key", "authorization", "secret"}
REDACTED_VALUE = "***"


def redact_sensitive_fields(logger, name: str, event_dict: dict[str, Any]) -> dict[str, Any]:
	"""
	Redact values for sensitive field names (case-insensitive match on keys).
	This is a last-resort safety net: developers must still avoid logging whole bodies,
	personal data, and nested sensitive structures.
	
	Sensitive fields: password, token, api_key, authorization, secret
	"""
	redacted = {}
	for key, value in event_dict.items():
		# Case-insensitive comparison for field names
		if key.lower() in SENSITIVE_FIELD_NAMES:
			redacted[key] = REDACTED_VALUE
		else:
			redacted[key] = value
	return redacted


def configure_logging() -> None:
	"""
	Configure standard Python logging with structlog integration.
	Outputs one JSON object per application event.
	Integrates with Python logging, includes ISO timestamp processor,
	redacts sensitive field values, and uses JSONRenderer as the final renderer.
	
	Redaction processor masks values for fields: password, token, api_key, authorization, secret.
	This is a last-resort safety net; developers must still avoid logging whole bodies,
	personal data, and nested sensitive structures.
	"""
	logging_config = {
		"version": 1,
		"disable_existing_loggers": False,
		"formatters": {
			"standard": {
				"format": "%(message)s"
			},
		},
		"handlers": {
			"default": {
				"level": "INFO",
				"class": "logging.StreamHandler",
				"formatter": "standard",
			},
		},
		"loggers": {
			"app.services.device_service": {
				"level": "INFO",
				"handlers": ["default"],
				"propagate": False,
			},
			"app.routes.devices": {
				"level": "INFO",
				"handlers": ["default"],
				"propagate": False,
			},
		},
		"root": {
			"level": "INFO",
			"handlers": ["default"],
		},
	}

	dictConfig(logging_config)

	structlog.configure(
		processors=[
			structlog.contextvars.merge_contextvars,
			structlog.processors.add_log_level,
			structlog.processors.TimeStamper(fmt="iso"),
			redact_sensitive_fields,
			structlog.processors.JSONRenderer(),
		],
		context_class=dict,
		logger_factory=structlog.stdlib.LoggerFactory(),
		cache_logger_on_first_use=True,
	)
