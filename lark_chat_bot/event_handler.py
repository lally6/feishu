import json
import re
from message_api import (
    get_quoted_message, 
    send_reply_message, 
    process_analysis_links, 
    build_reply_message,
    build_stc_jobs,
    check_and_store_message_id,
    extract_text_from_message_content
)
from django_api import send_job_list_to_django
from user_api import get_user_info_by_union_id
from workitem_api import create_work_item, extract_work_item_request
from data.load_data import detect_subsys_from_message, get_subsys_value

def do_p2_im_message_receive_v1(data, client):
    # 获取消息的基本信息
    message = data.event.message
    sender = data.event.sender
    chat_id = message.chat_id
    message_type = message.message_type
    content_str = getattr(message, 'content', "")
    sender_id = sender.sender_id
    open_id = sender_id.open_id

    # 获取消息ID并检查是否已存在
    message_id = getattr(message, 'message_id', "")
    if message_id:
        if check_and_store_message_id(message_id):
            print(f"消息ID {message_id} 已存在，停止处理")
            return

    message_content = json.loads(content_str)
    print(f"收到消息: {message_content}")

    # 提取消息文本内容
    msg_text = extract_text_from_message_content(message_content)
    print(f"提取的消息文本内容: {msg_text}")

    # 提取引用消息内容
    quoted_message = None
    if hasattr(message, 'parent_id') and message.parent_id:
        quoted_message = get_quoted_message(client, message.parent_id, chat_id)
        if quoted_message:
            print(f"被引用的消息: {quoted_message[:50]}...")

    # 判断是否为问题分析
    analysis_keywords = ["问题分析", "问题定位", "分析问题", "定位问题"]
    has_analysis_keyword = any(kw in msg_text for kw in analysis_keywords)
    # 判断是否存在工作项请求
    work_item_req = extract_work_item_request(message_content, extract_text_from_message_content)

    if has_analysis_keyword:
        print("检测到问题分析关键词，开始提取链接...")
        
        # 结合当前消息和引用消息进行链接提取
        combined_text = msg_text
        if quoted_message:
            combined_text += "\n" + quoted_message
        
        result = process_analysis_links(combined_text)
        
        if result.get("has_links"):
            print(f"已提取到 {len(result.get('gerrit_links', []))} 个 Gerrit 链接和 {len(result.get('jenkins_jobs', []))} 个 Jenkins 链接")
            
            # 构建并发送统一的回复消息（包含所有链接信息）
            reply_message = build_reply_message(msg_text, open_id, result, quoted_message)
            send_reply_message(client, reply_message, chat_id)
            
            # 处理 Jenkins 链接（发送到STC）
            jenkins_jobs = result.get('jenkins_jobs', [])
            if jenkins_jobs:
                # 构建发送到STC的截断链接
                truncated_jobs = build_stc_jobs(jenkins_jobs)
                
                if truncated_jobs:
                    print(f"准备发送Jenkins链接到STC: {truncated_jobs}")
                    
                    # 获取消息相关信息并发送到STC（使用截断链接）
                    user_id = open_id
                    chat_type = getattr(message, 'chat_type', "")
                    
                    success = send_job_list_to_django(truncated_jobs, user_id, chat_id, chat_type, message_id)
                    if success:
                        print("✅ Jenkins链接已成功发送到STC")
                    else:
                        print("❌ 发送Jenkins链接到STC时出错")
                else:
                    # 如果无法截断Jenkins链接，发送错误消息
                    send_reply_message(client, "无法解析Jenkins链接", chat_id, open_id)
                    return
            
            # 处理完所有链接后统一返回
            return
            
        else:
            print("未提取到任何链接")
            send_reply_message(client, "⚠️ 未在消息中找到任何 Gerrit 或 Jenkins 链接", chat_id, open_id)
            return
        
    if work_item_req:
        print(f"检测到工作项创建请求: {work_item_req['name']}")
        union_id = sender_id.union_id
        user_info = get_user_info_by_union_id(union_id)
        print(f"通过union_id获取到用户信息: {user_info}")
        if not user_info or not user_info.get("user_key"):
            send_reply_message(client, "❌ 无法获取发送者的项目user_key，请确保用户在项目中有相应权限", chat_id, open_id)
            return
        
        # 从消息中自动检测Subsys类型
        message_text = extract_text_from_message_content(message_content)
        detected_subsys = detect_subsys_from_message(message_text)
        
        result = create_work_item(
            work_item_name=work_item_req['name'],
            sender_user_key=user_info["user_key"],
            description=work_item_req['description'],
            subsys_key=detected_subsys
        )
        if result and "error" not in result:
            msg = f"✅ 工作项创建成功！\n\n工作项名称: {work_item_req['name']}"
            if result.get("work_item_id"):
                msg += f"\n工作项ID: {result['work_item_id']}"
            if result.get("web_url"):
                msg += f"\n工作项链接: {result['web_url']}"
            if result.get("creator_info"):
                msg += f"\n{result['creator_info']}"
            
            # 显示检测到的Subsys信息
            if detected_subsys:
                subsys_value = get_subsys_value(detected_subsys)
                msg += f"\nSubsys类别: {detected_subsys} (负责人ID: {subsys_value})"
            else:
                default_value = get_subsys_value('default')
                msg += f"\nSubsys类别: 默认 (负责人ID: {default_value})"
            
            send_reply_message(client, msg, chat_id, open_id)
            return
        else:
            error_msg = result.get("error", "未知错误") if result else "创建失败"
            send_reply_message(client, f"❌ 工作项创建失败\n\n错误信息: {error_msg}", chat_id, open_id)
            return

    # 处理其他消息 - 提供功能说明
    help_message = (
        "👋 您好！我是智能助手机器人\n\n"
        "🔧 目前支持以下功能：\n"
        "• 📋 **问题分析**：引用Jenkins、Gerrit链接，发送包含'问题分析'、'问题定位'等关键词的消息，我会帮您提取和分析\n"
        "• 🎫 **创建工单**：引用问题Jenkins链接，发送包含'提单'、'创建工单'等关键词的消息，我会帮您创建工单\n\n"
        "💡 如需其他帮助，请联系开发团队~"
    )
    send_reply_message(client, help_message, chat_id, open_id)

