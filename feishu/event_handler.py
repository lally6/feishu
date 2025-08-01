import json
import re
from message_api import (
    get_quoted_message, 
    send_reply_message, 
    process_analysis_links, 
    build_reply_message
)
from user_api import get_user_info_by_union_id
from workitem_api import create_work_item

def extract_work_item_request(message_content: dict) -> dict:
    if not isinstance(message_content, dict) or "text" not in message_content:
        return None
    text = message_content["text"]
    print(f"解析消息文本: {text}")
    create_keywords = ["创建工作项", "新建工作项", "创建任务", "新建任务", "创建需求", "新建需求", "创建工作项：", "新建工作项："]
    has_create_keyword = any(keyword in text for keyword in create_keywords)
    if has_create_keyword:
        print("检测到工作项创建关键词")
        pattern1 = r"(?:创建工作项|新建工作项|创建任务|新建任务|创建需求|新建需求)[:：]\s*(.+)"
        match1 = re.search(pattern1, text)
        if match1:
            work_item_name = match1.group(1).strip()
            print(f"通过模式1提取到工作项名称: {work_item_name}")
            return {
                "name": work_item_name,
                "description": f"通过飞书机器人@消息创建 - {work_item_name}"
            }
        cleaned_text = re.sub(r"@\w+\s*", "", text).strip()
        for keyword in create_keywords:
            cleaned_text = cleaned_text.replace(keyword, "").strip()
        cleaned_text = re.sub(r"^[:：\s]+", "", cleaned_text).strip()
        if cleaned_text:
            print(f"通过模式2提取到工作项名称: {cleaned_text}")
            return {
                "name": cleaned_text,
                "description": f"通过飞书机器人@消息创建 - {cleaned_text}"
            }
        print("未能提取到具体工作项名称，使用默认名称")
        return {
            "name": "通过机器人创建的工作项",
            "description": "用户通过@机器人创建工作项，但未指定具体名称"
        }
    return None

def do_p2_im_message_receive_v1(data, client):
    message = data.event.message
    sender = data.event.sender
    chat_id = message.chat_id
    message_type = message.message_type
    content_str = getattr(message, 'content', "")
    sender_id = sender.sender_id
    print(f"发送者信息: {sender_id}")
    union_id = sender_id.union_id
    print(f"获取到union_id: {union_id}")
    user_info = get_user_info_by_union_id(union_id)
    print(f"通过union_id获取到用户信息: {user_info}")
    message_content = json.loads(content_str)
    print(f"收到消息: {message_content}")

    quoted_message = None
    if hasattr(message, 'parent_id') and message.parent_id:
        print("检测到回复消息，获取被引用的消息内容...")
        quoted_message = get_quoted_message(client, message.parent_id, chat_id)
        if quoted_message:
            print(f"被引用的消息: {quoted_message[:50]}...")
        else:
            print("⚠️ 引用消息获取失败或为空")

    # 新需求：问题分析关键词，提取链接并发送到 stc
    analysis_keywords = ["问题分析", "问题定位", "分析问题", "定位问题"]
    msg_text = message_content.get("text", "") if isinstance(message_content, dict) else ""
    quoted_text = quoted_message if quoted_message else ""
    
    # 检查是否包含问题分析关键词
    has_analysis_keyword = any(kw in msg_text for kw in analysis_keywords) or any(kw in quoted_text for kw in analysis_keywords)
    
    if has_analysis_keyword:
        print("检测到问题分析关键词，开始提取链接...")
        print(f"当前消息文本: '{msg_text}'")
        print(f"引用消息文本: '{quoted_text}'")
        
        # 使用 message_api 中的函数处理链接提取
        result = process_analysis_links(msg_text, quoted_text)
        
        # 只发送详细回复消息，不发送 stc 消息
        if result.get("has_links"):
            print(f"已提取到 {len(result.get('gerrit_links', []))} 个 Gerrit 链接和 {len(result.get('jenkins_jobs', []))} 个 Jenkins 链接")
            
            # 构建详细回复消息
            reply = build_reply_message(msg_text, "", result)
            send_reply_message(client, reply, chat_id)
            return  # 处理完问题分析后直接返回
        else:
            print("未提取到任何链接")
            send_reply_message(client, "⚠️ 未在消息中找到任何 Gerrit 或 Jenkins 链接", chat_id)
            return

    if hasattr(message, 'mentions') and message.mentions:
        print(f"消息包含@信息，共{len(message.mentions)}个")
        if isinstance(message_content, dict) and "text" in message_content:
            work_item_req = extract_work_item_request(message_content)
            if work_item_req:
                print(f"检测到工作项创建请求: {work_item_req['name']}")
                if not user_info or not user_info.get("user_key"):
                    send_reply_message(client, "❌ 无法获取发送者的项目user_key，请确保用户在项目中有相应权限", chat_id)
                    return
                result = create_work_item(
                    work_item_name=work_item_req['name'],
                    sender_user_key=user_info["user_key"],
                    description=work_item_req['description']
                )
                if result and "error" not in result:
                    msg = f"✅ 工作项创建成功！\n\n工作项名称: {work_item_req['name']}"
                    if result.get("work_item_id"):
                        msg += f"\n工作项ID: {result['work_item_id']}"
                    if result.get("web_url"):
                        msg += f"\n工作项链接: {result['web_url']}"
                    if result.get("creator_info"):
                        msg += f"\n{result['creator_info']}"
                    send_reply_message(client, msg, chat_id)
                    return
                else:
                    error_msg = result.get("error", "未知错误") if result else "创建失败"
                    send_reply_message(client, f"❌ 工作项创建失败\n\n错误信息: {error_msg}", chat_id)
                    return

    if message_type == "text":
        reply = "请问有什么问题"
        if quoted_message:
            reply = f"我看到您引用了消息：「{quoted_message}」\n\n{reply}"
        send_reply_message(client, reply, chat_id)

