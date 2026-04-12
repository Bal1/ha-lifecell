"""Constants for the Lifecell integration."""

from datetime import timedelta

DOMAIN = "lifecell"

CONF_MSISDN = "msisdn"
CONF_PASSWORD = "password"

BASE_URI = "https://api.lifecell.com.ua/mobile/"
ACCESS_KEY_CODE = "7"
APPLICATION_KEY = "E6j_$4UnR_)0b"

UPDATE_INTERVAL_DAY = timedelta(minutes=15)
UPDATE_INTERVAL_NIGHT = timedelta(minutes=30)

DAY_START_HOUR = 6
DAY_END_HOUR = 23
