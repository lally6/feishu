import lark_oapi as lark

def get_client(app_id, app_secret, log_level=lark.LogLevel.DEBUG):
    return lark.Client.builder() \
        .app_id(app_id) \
        .app_secret(app_secret) \
        .log_level(log_level) \
        .build()
