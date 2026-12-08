from django.conf import settings


def evaluation_tools(request):
    return {"EVALUATION_TOOLS": settings.EVALUATION_TOOLS}
