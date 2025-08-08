import os
import json
import requests


class DjangoConfig:
    def __init__(self):
        self.django_api_url = os.getenv("DJANGO_API_URL", "http://10.99.65.75:8088/api/jenkins/analysis/")
        self.django_auth_token = os.getenv("DJANGO_AUTH_TOKEN")


def send_job_list_to_django(jobs: list, user_id: str, chat_id: str, chat_type: str, message_id: str):
    """发送失败的Jenkins任务到Django API"""
    config = DjangoConfig()
    
    data = {
        "user_id": user_id,
        "chat_id": chat_id,
        "chat_type": chat_type,
        "message_id": message_id,
        "jenkins_urls": jobs,
    }
    
    headers = {"Content-Type": "application/json"}
    if config.django_auth_token:
        headers["Authorization"] = f"Token {config.django_auth_token}"
    
    print(f"Sending job list to Django: {data}")
    
    try:
        # 设置超时时间和重试机制
        resp = requests.post(
            config.django_api_url, 
            headers=headers, 
            data=json.dumps(data),
            timeout=30  # 30秒超时
        )
        if resp.ok:
            print(f"Django API response: {resp.text}")
            return True
        else:
            print(f"API error: status={resp.status_code}, body={resp.text}")
            return False
    except requests.exceptions.Timeout:
        print("Django API request timeout")
        return False
    except requests.exceptions.ConnectionError as e:
        print(f"Django API connection error: {e}")
        return False
    except Exception as e:
        print(f"Failed to send request to Django: {e}")
        return False
