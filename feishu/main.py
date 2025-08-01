import lark_oapi as lark
from lark_client import get_client
from event_handler import do_p2_im_message_receive_v1

def main():
    app_id = "cli_a808bf830339100b"
    app_secret = "pTKWtXV2oElW35GzYaxwOg4QbFwsTS73"
    client = get_client(app_id, app_secret)
    event_handler = lark.EventDispatcherHandler.builder("", "") \
        .register_p2_im_message_receive_v1(lambda data: do_p2_im_message_receive_v1(data, client)) \
        .build()
    print(f"\n=== 启动WebSocket连接 ===")
    ws_client = lark.ws.Client(app_id, app_secret,
                               event_handler=event_handler,
                               log_level=lark.LogLevel.DEBUG)
    ws_client.start()

if __name__ == "__main__":
    main()
