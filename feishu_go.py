import os
import re
import json
import logging
import requests
from typing import List, Dict, Any, Optional

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')

# 正则表达式
GERRIT_LINK_REGEX = re.compile(r'https?://sh-gerrit\.xiaopeng\.local/c/[^/\s]+/[^/\s]+/\+/\d+')
JENKINS_LINK_REGEX = re.compile(r'https?://sdv-jenkins\.xiaopeng\.local/[^\s"<>:]+')
JENKINS_STATUS_REGEX = re.compile(r'(SUCCESS|FAILURE|UNSTABLE)')

class Config:
    def __init__(self):
        self.app_id = os.getenv("APP_ID")
        self.app_secret = os.getenv("APP_SECRET")
        self.django_api_url = os.getenv("DJANGO_API_URL", "http://10.99.65.75:8088/api/jenkins/analysis/")
        self.django_auth_token = os.getenv("DJANGO_AUTH_TOKEN")
        if not self.app_id or not self.app_secret:
            raise ValueError("APP_ID and APP_SECRET environment variables are required")

def extract_gerrit_links(text: str) -> List[str]:
    matches = GERRIT_LINK_REGEX.findall(text)
    if matches:
        logging.info(f"Found {len(matches)} Gerrit links via regex")
    return matches

def extract_jenkins_links(text: str) -> List[str]:
    matches = JENKINS_LINK_REGEX.findall(text)
    links = []
    for match in matches:
        match = match.rstrip(",.;:?!)")
        if match not in links:
            links.append(match)
    if links:
        logging.info(f"Found {len(links)} Jenkins links via regex")
    return links

def extract_jenkins_jobs(text: str, links: Optional[List[str]] = None) -> List[Dict[str, str]]:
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

def send_job_list_to_django(config: Config, jobs: List[Dict[str, str]], user_id: str, chat_id: str, chat_type: str, message_id: str):
    data = {
        "urls": jobs,
        "user_id": user_id,
        "chat_id": chat_id,
        "chat_type": chat_type,
        "message_id": message_id,
    }
    headers = {"Content-Type": "application/json"}
    if config.django_auth_token:
        headers["Authorization"] = f"Token {config.django_auth_token}"
    logging.info(f"Sending job list to Django: {data}")
    resp = requests.post(config.django_api_url, headers=headers, data=json.dumps(data))
    if not resp.ok:
        logging.error(f"API error: status={resp.status_code}, body={resp.text}")
        return False
    logging.info(f"Django API response: {resp.text}")
    return True

def build_reply_message(msg_text: str, is_group_chat: bool, sender_openid: str, result: Dict[str, Any]) -> str:
    lines = []
    if is_group_chat and sender_openid:
        lines.append(f"@{sender_openid}")
    lines.append(f"收到消息: {msg_text}")
    if result.get("has_links") or result.get("has_comments"):
        lines.append("📋 从引用消息中提取到以下信息:")
        if result.get("gerrit_links"):
            lines.append("🔗 Gerrit 链接:")
            for i, link in enumerate(result["gerrit_links"], 1):
                lines.append(f"{i}. {link}")
        if result.get("jenkins_links") or result.get("jenkins_jobs"):
            lines.append("🔄 Jenkins 链接:")
            if result.get("jenkins_jobs"):
                for i, job in enumerate(result["jenkins_jobs"], 1):
                    status_icon = {"SUCCESS": "✅", "FAILURE": "❌", "UNSTABLE": "⚠️"}.get(job["status"], "❓")
                    lines.append(f"{i}. {status_icon} {job['status']}: {job['url']}")
            elif result.get("jenkins_links"):
                for i, link in enumerate(result["jenkins_links"], 1):
                    lines.append(f"{i}. {link}")
    else:
        lines.append("⚠️ 未从引用消息中提取到任何 Gerrit、Jenkins 链接或评论信息。")
    return "\n".join(lines)

def handle_message(event: Dict[str, Any], config: Config):
    # 这里只处理文本消息
    message_type = event.get("message", {}).get("message_type")
    if message_type != "text":
        logging.info(f"Skipping non-text message type: {message_type}")
        return

    # 解析消息内容
    content = event["message"].get("content", "")
    try:
        msg_content = json.loads(content)
        msg_text = msg_content.get("text", "")
    except Exception as e:
        logging.error(f"Failed to parse message content: {e}")
        msg_text = "解析消息失败，请发送文本消息"

    # 提取 Jenkins 链接
    jenkins_links = extract_jenkins_links(msg_text)
    jenkins_jobs = extract_jenkins_jobs(msg_text, jenkins_links)
    has_links = bool(jenkins_links or jenkins_jobs)

    # 处理问题定位请求，发送失败的 Jenkins 任务到 Django
    if "问题定位" in msg_text and jenkins_jobs:
        failed_jobs = [job for job in jenkins_jobs if job["status"] != "SUCCESS"]
        logging.info(f"不成功的Jenkins任务列表: {failed_jobs}")
        if failed_jobs:
            user_id = event.get("sender", {}).get("sender_id", {}).get("open_id", "")
            chat_id = event["message"].get("chat_id", "")
            chat_type = event["message"].get("chat_type", "")
            message_id = event["message"].get("message_id", "")
            send_job_list_to_django(config, failed_jobs, user_id, chat_id, chat_type, message_id)

    # 构建回复消息
    sender_openid = event.get("sender", {}).get("sender_id", {}).get("open_id", "")
    is_group_chat = event["message"].get("chat_type") == "group"
    result = {
        "gerrit_links": extract_gerrit_links(msg_text),
        "jenkins_links": jenkins_links,
        "jenkins_jobs": jenkins_jobs,
        "has_links": has_links,
        "has_comments": False,  # 评论处理略
    }
    reply = build_reply_message(msg_text, is_group_chat, sender_openid, result)
    # 发送消息（略，需调用飞书 SDK）

def main():
    logging.info("正在初始化飞书机器人...")
    config = Config()
    # 初始化飞书 SDK 客户端（略）
    # 监听消息事件并调用 handle_message（略）

if __name__ == "__main__":
    main()