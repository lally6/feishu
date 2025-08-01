from time import sleep
import lark_oapi as lark
import requests
import json
import re

# 全局客户端变量，用于发送消息
client = None

# 飞书工作项配置
WORK_ITEM_CONFIG = {
    "plugin_id": "MII_6882E7C2CC660002",
    "plugin_secret": "29B9C2E3ED58F45891535379D9D23A86",
    "project_key": "6882edf03d69c2cef76ffab7",
    "project_alias": "ag3r0w",  # 项目别名，用于构建正确的工作项链接
    "user_key": "7506238763601756161",  # 默认用户key，现在由发送消息者动态替换
    "work_item_type_key": "issue",
    "api_base_url": "https://project.feishu.cn/open_api"
}

def get_quoted_message(message_id: str, chat_id: str) -> str:
    """获取被引用的消息内容"""
    request = lark.im.v1.GetMessageRequest.builder() \
        .message_id(message_id) \
        .build()
    
    response = client.im.v1.message.get(request)
    if not response.success() or not response.data:
        return None
    
    items = response.data.items
    if not items or len(items) == 0:
        return None
    
    message_obj = items[0]
    if hasattr(message_obj, 'body') and hasattr(message_obj.body, 'content'):
        try:
            content = json.loads(message_obj.body.content)
            if isinstance(content, dict) and "text" in content:
                return content["text"]
            else:
                return str(content)
        except:
            return message_obj.body.content
    
    return None



def get_plugin_token():
    """获取插件访问凭证"""
    url = f"{WORK_ITEM_CONFIG['api_base_url']}/authen/plugin_token"
    headers = {"Content-Type": "application/json"}
    data = {
        "plugin_id": WORK_ITEM_CONFIG["plugin_id"],
        "plugin_secret": WORK_ITEM_CONFIG["plugin_secret"],
        "type": 1
    }
    
    response = requests.post(url=url, headers=headers, data=json.dumps(data))
    result = response.json()
    token = result.get("data", {}).get("token")
    print(f"✅ 插件Token获取成功: {token}")
    return token

def get_user_key_by_union_id(union_id: str) -> str:
    """通过open_id或union_id获取用户的user_key"""
    if not union_id:
        return None
    try:
        # 使用飞书项目API获取user_key
        token = get_plugin_token()
            
        url = f"{WORK_ITEM_CONFIG['api_base_url']}/user/query"
        headers = {
            "Content-Type": "application/json",
            "X-User-Key": "7506238763601756161",
            "X-PLUGIN-TOKEN": token
        }

        data = {"out_ids": [union_id]}
        print(f"通过union_id查询用户: {union_id}")
        
        response = requests.post(url, headers=headers, json=data)
        result = response.json()

        if "data" in result and isinstance(result["data"], list) and result["data"]:
            user_key = result["data"][0].get("user_key")
            print(f"提取到的 user_key: {user_key}")
            return user_key
            
    except Exception as e:
        print(f"❌ 查询用户信息异常: {str(e)}")
        return union_id

def create_work_item(work_item_name: str, sender_user_key: str, description: str = None):
    """创建工作项"""
    token = get_plugin_token()
    if not token:
        return {"error": "无法获取插件访问凭证"}
    
    url = f"{WORK_ITEM_CONFIG['api_base_url']}/{WORK_ITEM_CONFIG['project_key']}/work_item/create"
    
    # 测试阶段：必须使用发送者的user_key
    user_key_to_use = sender_user_key
    
    headers = {
        "Content-Type": "application/json",
        "X-PLUGIN-TOKEN": token,
        "X-USER-KEY": user_key_to_use
    }
    
    print(f"创建工作项请求信息:")
    print(f"URL: {url}")
    print(f"X-USER-KEY: {user_key_to_use}")
    print(f"X-PLUGIN-TOKEN: {token[:20]}...")
    
    field_value_pairs = [
        {
            "field_type_key": "select",
            "field_key": "field_b2f3c8", 
            "field_value": {"value": "84nodd_bd"}
        },
        # {
        #     "field_type_key": "select",
        #     "field_key": "field_1e63a1", 
        #     "field_value": {"value": "_nlltrcyt"}
        # },
        {
            "field_key": "owner",
            "field_type_key": "user",
            "field_value": user_key_to_use  # 设置发送者为工作项负责人
        },
        {
            "field_type_key": "multi_user",
            "field_key": "current_status_operator", 
            "field_value": [user_key_to_use]  # 设置发送者为当前状态操作者
        },
        {
            "field_type_key": "multi_user",
            "field_key": "watchers", 
            "field_value": [user_key_to_use]  # 设置发送者为关注者
        }
    ]
    
    if description:
        # 在描述中包含实际发送者信息
        enhanced_description = f"{description}\n\n创建者: {sender_user_key}"
        field_value_pairs.append({
            "field_key": "description",
            "field_value": enhanced_description
        })
    
    data = {
        "work_item_type_key": WORK_ITEM_CONFIG["work_item_type_key"],
        "name": work_item_name,
        "template_id": 3391121,
        "field_value_pairs": field_value_pairs
    }
    
    response = requests.post(url, headers=headers, json=data)
    
    print(f"响应状态码: {response.status_code}")
    print(f"响应内容: {response.text}")
    
    if response.status_code == 401:
        return {"error": "认证失败：发送者没有项目管理权限，请联系管理员添加权限"}
    elif response.status_code == 400:
        try:
            error_info = response.json()
            error_msg = error_info.get("err_msg", "请求参数错误")
            return {"error": f"请求失败：{error_msg}"}
        except:
            return {"error": "请求参数错误"}
    
    if response.status_code == 200:
        result = response.json()
        err_code = result.get("err_code", -1)
        if err_code == 0:
            work_item_id = result.get("data")
            work_item_info = {
                "work_item_id": work_item_id,
                "name": work_item_name,
                "web_url": f"https://project.feishu.cn/{WORK_ITEM_CONFIG['project_alias']}/issue/detail/{work_item_id}",
                "creator_info": f"由 {sender_user_key} 创建和负责"
            }
            print(f"✅ 工作项创建成功: {work_item_name} (ID: {work_item_id})")
            return work_item_info
        else:
            error_msg = result.get("err_msg", "未知错误")
            print(f"❌ 工作项创建失败: {error_msg}")
            return {"error": error_msg}
    else:
        return {"error": f"请求失败，状态码: {response.status_code}"}

def extract_work_item_request(message_content: dict) -> dict:
    """从@机器人的消息内容中提取工作项创建请求"""
    if not isinstance(message_content, dict) or "text" not in message_content:
        return None
    
    text = message_content["text"]
    print(f"解析消息文本: {text}")
    
    # 检查是否包含创建工作项的关键词
    create_keywords = ["创建工作项", "新建工作项", "创建任务", "新建任务", "创建需求", "新建需求", "创建工作项：", "新建工作项："]
    
    has_create_keyword = any(keyword in text for keyword in create_keywords)
    
    if has_create_keyword:
        print("检测到工作项创建关键词")
        
        # 模式1: "创建工作项：名称" 或 "创建工作项: 名称"
        pattern1 = r"(?:创建工作项|新建工作项|创建任务|新建任务|创建需求|新建需求)[:：]\s*(.+)"
        match1 = re.search(pattern1, text)
        
        if match1:
            work_item_name = match1.group(1).strip()
            print(f"通过模式1提取到工作项名称: {work_item_name}")
            return {
                "name": work_item_name,
                "description": f"通过飞书机器人@消息创建 - {work_item_name}"
            }
        
        # 模式2: @机器人后直接跟工作项名称
        # 先移除@mention部分
        cleaned_text = re.sub(r"@\w+\s*", "", text).strip()
        
        # 移除创建关键词
        for keyword in create_keywords:
            cleaned_text = cleaned_text.replace(keyword, "").strip()
        
        # 移除常见的标点符号
        cleaned_text = re.sub(r"^[:：\s]+", "", cleaned_text).strip()
        
        if cleaned_text:
            print(f"通过模式2提取到工作项名称: {cleaned_text}")
            return {
                "name": cleaned_text,
                "description": f"通过飞书机器人@消息创建 - {cleaned_text}"
            }
        
        # 模式3: 如果只有关键词没有具体名称，使用默认名称
        print("未能提取到具体工作项名称，使用默认名称")
        return {
            "name": "通过机器人创建的工作项",
            "description": "用户通过@机器人创建工作项，但未指定具体名称"
        }
    
    return None

def send_reply_message(text: str, chat_id: str):
    """发送回复消息"""
    reply_content = {"text": text}
    
    request = lark.im.v1.CreateMessageRequest.builder() \
        .receive_id_type("chat_id") \
        .request_body(lark.im.v1.CreateMessageRequestBody.builder()
                     .receive_id(chat_id)
                     .msg_type("text")
                     .content(lark.JSON.marshal(reply_content))
                     .build()) \
            .build()
    
    response = client.im.v1.message.create(request)
    if response.success():
        print(f"自动回复发送成功: {text[:50]}...")
    else:
        print(f"自动回复发送失败: {response.msg}")
    
    import time
    time.sleep(0.5)

def do_p2_im_message_receive_v1(data: lark.im.v1.P2ImMessageReceiveV1) -> None:
    """消息处理主函数"""
    message = data.event.message
    sender = data.event.sender
    chat_id = message.chat_id
    message_type = message.message_type
    message_id = message.message_id
    content_str = getattr(message, 'content', "")
    
    # 获取发送者union_id和user_key

    sender_union_id = None
    sender_user_key = None
  
    sender_id = sender.sender_id
    print(f"发送者信息: {sender_id}")

    sender_union_id = sender_id.union_id
    print(f"获取到union_id: {sender_union_id}")
  
    sender_user_key = get_user_key_by_union_id(sender_union_id)
    print(f"通过union_id获取到user_key: {sender_user_key}")
    
    message_content = json.loads(content_str)
    print(f"收到消息: {message_content}")
    # 收到消息: {'text': '@_user_1 创建工作项：测试需求7'}

    quoted_message_content = None
    
    # 检查回复消息，只获取直接引用的消息
    if hasattr(message, 'parent_id') and message.parent_id:
        print(f"检测到回复消息，获取被引用的消息内容...")
        quoted_message_content = get_quoted_message(message.parent_id, chat_id)
        if quoted_message_content:
            print(f"被引用的消息: {quoted_message_content[:50]}...")
    
    # 检查@机器人命令
    if hasattr(message, 'mentions') and message.mentions:
        print(f"消息包含@信息，共{len(message.mentions)}个")
        
        if isinstance(message_content, dict) and "text" in message_content:
        
            # 工作项创建命令
            work_item_request = extract_work_item_request(message_content)
            if work_item_request:
                print(f"检测到工作项创建请求: {work_item_request['name']}")
                
                if not sender_user_key:
                    error_message = "❌ 无法获取发送者的项目user_key，请确保用户在项目中有相应权限"
                    send_reply_message(error_message, chat_id)
                    return
                
                result = create_work_item(
                    work_item_name=work_item_request['name'],
                    sender_user_key=sender_user_key,  # 修正参数名
                    description=work_item_request['description']
                )
                
                if result and "error" not in result:
                    work_item_id = result.get("work_item_id", "")
                    work_item_url = result.get("web_url", "")
                    creator_info = result.get("creator_info", "")
                    success_message = f"✅ 工作项创建成功！\n\n工作项名称: {work_item_request['name']}"
                    
                    if work_item_id:
                        success_message += f"\n工作项ID: {work_item_id}"
                    if work_item_url:
                        success_message += f"\n工作项链接: {work_item_url}"
                    if creator_info:
                        success_message += f"\n{creator_info}"
                    
                    send_reply_message(success_message, chat_id)
                    return
                else:
                    error_msg = result.get("error", "未知错误") if result else "创建失败"
                    fail_message = f"❌ 工作项创建失败\n\n错误信息: {error_msg}"
                    send_reply_message(fail_message, chat_id)
                    return
    
    # 普通消息回复
    if message_type == "text":
        reply_text = "请问有什么问题"
        
        if quoted_message_content:
            reply_text = f"我看到您引用了消息：「{quoted_message_content}」\n\n{reply_text}"
        
        send_reply_message(reply_text, chat_id)


event_handler = lark.EventDispatcherHandler.builder("", "") \
    .register_p2_im_message_receive_v1(do_p2_im_message_receive_v1) \
    .build()
def main():
    global client
    client = lark.Client.builder() \
        .app_id("cli_a808bf830339100b") \
        .app_secret("pTKWtXV2oElW35GzYaxwOg4QbFwsTS73") \
        .log_level(lark.LogLevel.DEBUG) \
        .build()
    
    print(f"\n=== 启动WebSocket连接 ===")
    ws_client = lark.ws.Client("cli_a808bf830339100b", "pTKWtXV2oElW35GzYaxwOg4QbFwsTS73",
                               event_handler=event_handler,
                               log_level=lark.LogLevel.DEBUG)
    ws_client.start()
if __name__ == "__main__":
    main()