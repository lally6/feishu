import json
import re
import lark_oapi as lark

# 正则表达式，与 feishu_go.py 保持一致
GERRIT_LINK_REGEX = re.compile(r'https?://sh-gerrit\.xiaopeng\.local/c/[^/\s]+/[^/\s]+/\+/\d+')
JENKINS_LINK_REGEX = re.compile(r'https?://sdv-jenkins\.xiaopeng\.local/[^\s"<>:]+')
JENKINS_STATUS_REGEX = re.compile(r'(SUCCESS|FAILURE|UNSTABLE)')

def extract_gerrit_links(text: str) -> list:
    """提取文本中的 Gerrit 链接"""
    matches = GERRIT_LINK_REGEX.findall(text)
    if matches:
        print(f"Found {len(matches)} Gerrit links via regex")
    return matches

def extract_jenkins_links(text: str) -> list:
    """提取文本中的 Jenkins 链接"""
    matches = JENKINS_LINK_REGEX.findall(text)
    links = []
    for match in matches:
        match = match.rstrip(",.;:?!)")
        if match not in links:
            links.append(match)
    if links:
        print(f"Found {len(links)} Jenkins links via regex")
    return links

def extract_jenkins_jobs(text: str, links: list = None) -> list:
    """提取 Jenkins 任务信息，包括状态"""
    jobs = []
    if not links:
        links = extract_jenkins_links(text)
    
    for link in links:
        status = ""
        # 1. 精确匹配 "link : STATUS"
        exact_pattern = re.escape(link) + r'\s*:\s*([A-Z]+)'
        exact_match = re.search(exact_pattern, text)
        if exact_match:
            status = exact_match.group(1)
        else:
            # 2. 链接所在行的状态
            for line in text.splitlines():
                if link in line:
                    line_status = JENKINS_STATUS_REGEX.search(line)
                    if line_status:
                        status = line_status.group(1)
                        break
            # 3. 链接附近查找状态
            if not status:
                nearby_pattern = re.escape(link) + r'.*?(SUCCESS|FAILURE|UNSTABLE)'
                nearby_match = re.search(nearby_pattern, text)
                if nearby_match:
                    status = nearby_match.group(1)
        
        jobs.append({"url": link, "status": status})
    
    return jobs

def build_reply_message(msg_text: str, sender_openid: str, result: dict) -> str:
    """构建回复消息，效仿 feishu_go.py 的格式"""
    lines = []
    
    # 添加基本回复内容
    lines.append(f"收到消息: {msg_text}")
    
    # 添加提取到的链接信息
    if result.get("has_links"):
        lines.append("📋 从消息中提取到以下信息:")
        
        # 添加 Gerrit 链接
        if result.get("gerrit_links"):
            lines.append("🔗 Gerrit 链接:")
            for i, link in enumerate(result["gerrit_links"], 1):
                lines.append(f"{i}. {link}")
        
        # 添加 Jenkins 链接
        if result.get("jenkins_jobs"):
            lines.append("🔄 Jenkins 链接:")
            for i, job in enumerate(result["jenkins_jobs"], 1):
                # 根据状态添加不同的图标
                status_icon = {"SUCCESS": "✅", "FAILURE": "❌", "UNSTABLE": "⚠️"}.get(job.get("status", ""), "❓")
                if job.get("status"):
                    lines.append(f"{i}. {status_icon} {job['status']}: {job['url']}")
                else:
                    lines.append(f"{i}. {job['url']}")
        elif result.get("jenkins_links"):
            lines.append("🔄 Jenkins 链接:")
            for i, link in enumerate(result["jenkins_links"], 1):
                lines.append(f"{i}. {link}")
    else:
        lines.append("⚠️ 未从消息中提取到任何 Gerrit、Jenkins 链接信息。")
    
    return "\n".join(lines)

def build_stc_message(links_info: dict) -> str:
    """构建发送到 stc 的消息"""
    if not links_info.get("gerrit_links") and not links_info.get("jenkins_jobs"):
        return ""
    
    stc_msg = "🔍 问题分析链接如下：\n\n"
    
    if links_info.get("gerrit_links"):
        stc_msg += "🔗 Gerrit 链接：\n"
        for i, link in enumerate(links_info["gerrit_links"], 1):
            stc_msg += f"{i}. {link}\n"
        stc_msg += "\n"
    
    if links_info.get("jenkins_jobs"):
        stc_msg += "🔄 Jenkins 链接：\n"
        for i, job in enumerate(links_info["jenkins_jobs"], 1):
            status_icon = {"SUCCESS": "✅", "FAILURE": "❌", "UNSTABLE": "⚠️"}.get(job.get("status", ""), "❓")
            if job.get("status"):
                stc_msg += f"{i}. {status_icon} {job['status']}: {job['url']}\n"
            else:
                stc_msg += f"{i}. {job['url']}\n"
    
    return stc_msg

def process_analysis_links(msg_text: str, quoted_text: str) -> dict:
    """处理问题分析链接提取，返回结果字典"""
    # 提取消息和引用消息中的链接
    gerrit_links_msg = extract_gerrit_links(msg_text)
    jenkins_jobs_msg = extract_jenkins_jobs(msg_text)
    gerrit_links_quoted = extract_gerrit_links(quoted_text)
    jenkins_jobs_quoted = extract_jenkins_jobs(quoted_text)
    
    # 合并并去重
    all_gerrit_links = list(dict.fromkeys(gerrit_links_msg + gerrit_links_quoted))
    all_jenkins_jobs = jenkins_jobs_msg + jenkins_jobs_quoted
    
    # Jenkins jobs 去重（基于 URL）
    seen_urls = set()
    unique_jenkins_jobs = []
    for job in all_jenkins_jobs:
        if job["url"] not in seen_urls:
            unique_jenkins_jobs.append(job)
            seen_urls.add(job["url"])
    
    return {
        "gerrit_links": all_gerrit_links,
        "jenkins_jobs": unique_jenkins_jobs,
        "has_links": bool(all_gerrit_links or unique_jenkins_jobs)
    }

def get_quoted_message(client, message_id, chat_id):
    request = lark.im.v1.GetMessageRequest.builder() \
        .message_id(message_id) \
        .build()
    response = client.im.v1.message.get(request)
    if not response.success() or not response.data:
        print(f"获取引用消息失败: {response.msg if hasattr(response, 'msg') else 'Unknown error'}")
        return None
    items = response.data.items
    if not items or len(items) == 0:
        print("引用消息 items 为空")
        return None
    message_obj = items[0]
    if hasattr(message_obj, 'body') and hasattr(message_obj.body, 'content'):
        try:
            content = json.loads(message_obj.body.content)
            print(f"引用消息原始内容: {content}")
            
            # 处理不同类型的消息内容
            if isinstance(content, dict):
                # 普通文本消息
                if "text" in content:
                    return content["text"]
                # 富文本消息 - 提取所有文本内容
                elif "elements" in content:
                    text_parts = []
                    for element_group in content["elements"]:
                        if isinstance(element_group, list):
                            for element in element_group:
                                if isinstance(element, dict):
                                    if element.get("tag") == "text" and "text" in element:
                                        text_parts.append(element["text"])
                                    elif element.get("tag") == "a" and "href" in element:
                                        # 链接元素，同时保存链接文本和URL
                                        text_parts.append(element.get("text", ""))
                                        text_parts.append(element["href"])
                    return " ".join(text_parts)
                else:
                    return str(content)
            else:
                return str(content)
        except Exception as e:
            print(f"解析引用消息内容时出错: {e}")
            return message_obj.body.content
    print("引用消息没有 body.content")
    return None

def send_reply_message(client, text, chat_id):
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
