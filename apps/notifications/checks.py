from django.conf import settings
from django.core.checks import Error, Tags, register


@register(Tags.security, deploy=True)
def check_line_configuration(app_configs=None, **kwargs):
    errors = []
    if not settings.LINE_CHANNEL_SECRET:
        errors.append(
            Error(
                "LINE_CHANNEL_SECRET is required for webhook verification.",
                id="linebot.E001",
            )
        )
    if not settings.LINE_CHANNEL_ACCESS_TOKEN:
        errors.append(
            Error(
                "LINE_CHANNEL_ACCESS_TOKEN is required for message delivery.",
                id="linebot.E002",
            )
        )
    return errors
