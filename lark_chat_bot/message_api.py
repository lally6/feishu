import json
import re
from collections import deque
import lark_oapi as lark

# 正则表达式，与 feishu_go.py 保持一致
GERRIT_LINK_REGEX = re.compile(r'https?://sh-gerrit\.xiaopeng\.local/c/[^/\s]+/[^/\s]+/\+/\d+')
JENKINS_LINK_REGEX = re.compile(r'https?://sdv-jenkins\.xiaopeng\.local/[^\s"<>:\u4e00-\u9fff]+')
JENKINS_STATUS_REGEX = re.compile(r'(SUCCESS|FAILURE|UNSTABLE)')

# 全局消息ID存储器，使用deque实现先进先出，最大容量100
message_id_store = deque(maxlen=100)

def check_and_store_message_id(message_id: str) -> bool:
    """
    检查消息ID是否已存在，如果不存在则存储
    
    Args:
        message_id: 消息ID
        
    Returns:
        bool: True表示消息ID已存在，False表示消息ID不存在且已存储
    """
    
    if message_id in message_id_store:
        print(f"消息ID {message_id} 已存在")
        return True
    
    # 将新消息ID添加到存储器
    message_id_store.append(message_id)
    print(f"消息ID {message_id} 已存储，当前存储数量: {len(message_id_store)}")
    return False

def extract_text_from_message_content(message_content: dict) -> str:
    """
    从不同类型的消息内容中提取文本
    支持普通文本消息和富文本消息
    """
    if not isinstance(message_content, dict):
        return ""
    
    # 普通文本消息
    if "text" in message_content:
        return message_content["text"]
    
    # 富文本消息
    if "title" in message_content or "elements" in message_content:
        text_parts = []
        
        # 添加标题
        if "title" in message_content and message_content["title"]:
            text_parts.append(message_content["title"])
        return "\n".join(text_parts).strip()
    
    return ""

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
        
        # 如果未匹配到状态，不设置默认值，保持为空
        # 这样可以区分"没有检测到状态"和"真正的ABORTED状态"
        
        jobs.append({"url": link, "status": status})
    
    return jobs


def build_reply_message(msg_text: str, sender_openid: str, result: dict, quoted_message: str = None) -> str:
    """构建回复消息，按照用户要求的格式"""
    lines = []
    
    # 添加@发送者和基本回复内容
    at_sender = f"<at user_id=\"{sender_openid}\"></at>" if sender_openid else ""
    lines.append(f"{at_sender} 收到消息: {msg_text}")
    
    # 添加提取到的链接信息
    if result.get("has_links"):
        # 根据是否有引用消息决定提示文本
        if quoted_message:
            lines.append("📋 从引用消息中提取到以下信息:")
        else:
            lines.append("📋 从消息中提取到以下信息:")
        
        # 添加 Gerrit 链接
        if result.get("gerrit_links"):
            lines.append("🔗 Gerrit 链接:")
            for link in result["gerrit_links"]:
                lines.append(link)
        
        # 添加 Jenkins 链接
        if result.get("jenkins_jobs"):
            lines.append("🔄 Jenkins 链接:")
            for job in result["jenkins_jobs"]:
                # 检查是否有status，如果有则显示，如果没有则只显示链接
                status = job.get("status", "")
                if status:  # 如果检测到了status（不管是什么状态）
                    lines.append(f"{status}: {job['url']}")
                else:  # 如果没有检测到status
                    lines.append(job['url'])
        elif result.get("jenkins_links"):
            lines.append("🔄 Jenkins 链接:")
            for link in result["jenkins_links"]:
                lines.append(link)
    else:
        lines.append("⚠️ 未从消息中提取到任何 Gerrit、Jenkins 链接信息。")
    
    return "\n".join(lines)

def build_stc_jobs(jenkins_jobs: list) -> list:
    """构建发送到STC的截断Jenkins任务列表"""
    truncated_jobs = []
    for job in jenkins_jobs:
        original_url = job.get("url", "")
        
        # 检查URL是否已经是标准格式（以/数字/结尾）
        standard_pattern = r'https?://sdv-jenkins\.xiaopeng\.local/[^/]+/[^/]+/\d+/?$'
        if re.match(standard_pattern, original_url):
            # 如果已经是标准格式，确保以/结尾
            if not original_url.endswith('/'):
                truncated_url = original_url + "/"
            else:
                truncated_url = original_url
            print(f"Jenkins URL已是标准格式: {original_url} -> {truncated_url}")
        else:
            # 使用正则表达式截断 URL，保留到数字结尾
            # 例如：http://sdv-jenkins.xiaopeng.local/job/cst_xp5_xccp_patch_test/3645/allure/#suites... 
            # 截断为：http://sdv-jenkins.xiaopeng.local/job/cst_xp5_xccp_patch_test/3645/
            truncate_pattern = r'(https?://sdv-jenkins\.xiaopeng\.local/[^/]+/[^/]+/\d+)/?.*'
            match = re.match(truncate_pattern, original_url)
            if match:
                truncated_url = match.group(1) + "/"
                print(f"截断 Jenkins URL: {original_url} -> {truncated_url}")
            else:
                print(f"无法截断Jenkins URL: {original_url}")
                # 如果不匹配预期格式，返回空列表表示无法处理
                return []
        
        # 处理status：如果消息中含有status则使用，否则默认为ABORTED
        original_status = job.get("status", "")
        final_status = original_status if original_status else "ABORTED"
        
        if original_status:
            print(f"Jenkins任务使用消息中的status: {original_status}")
        else:
            print(f"Jenkins任务未检测到status，使用默认值: ABORTED")
        
        truncated_jobs.append({
            "jenkins_url": truncated_url,
            "status": final_status
        })
    return truncated_jobs

def process_analysis_links(text: str) -> dict:
    """处理问题分析链接提取，返回结果字典"""
    if not text:
        text = ""
    
    # 提取消息中的链接
    gerrit_links = extract_gerrit_links(text)
    jenkins_jobs = extract_jenkins_jobs(text)
    
    # 去重处理
    all_gerrit_links = list(dict.fromkeys(gerrit_links))
    
    # Jenkins jobs 去重（基于 URL）
    seen_urls = set()
    unique_jenkins_jobs = []
    for job in jenkins_jobs:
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

def send_reply_message(client, text, chat_id, sender_openid=None):
    """发送回复消息，可选择是否@发送者"""
    # 如果提供了sender_openid，则在消息前添加@用户
    if sender_openid:
        text = f"<at user_id=\"{sender_openid}\"></at> {text}"
    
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
