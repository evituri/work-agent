"""Limits checked by code."""

PROJECT_TITLE_MAX = 100
PROJECT_CITY_MAX = 100

MESSAGE_TEXT_MAX = 4000
PHOTOS_PER_MESSAGE = 10

PHOTO_MAX_BYTES = 15 * 1024 * 1024
PHOTOS_PER_PROJECT = 30

PACKAGE_TITLE_MAX = 100
PACKAGE_CONTENT_MAX = 50_000

# Requests to the model while answering one message (each tool round is one request).
MODEL_REQUESTS_PER_ANSWER = 8
