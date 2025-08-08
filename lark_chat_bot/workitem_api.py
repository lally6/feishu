from urllib import response
import requests
import json
import re
from config import WORK_ITEM_CONFIG
from user_api import get_plugin_token
from data.load_data import get_subsys_value

def extract_work_item_request(message_content: dict, extract_text_func) -> dict:
    """
    从消息内容中提取工作项创建请求
    
    Args:
        message_content: 消息内容字典
        extract_text_func: 文本提取函数
        
    Returns:
        dict: 工作项请求信息，如果不是工作项请求则返回None
    """
    if not isinstance(message_content, dict):
        return None
    
    # 使用传入的文本提取函数
    text = extract_text_func(message_content)
    
    if not text:
        return None
    
    create_keywords = ["创建工单", "创单", "创建缺陷单", "提单", "提单：", "创单：", "创建缺陷单："]
    has_create_keyword = any(keyword in text for keyword in create_keywords)
    
    if has_create_keyword:
        pattern1 = r"(?:创建工单|创单|创建缺陷单|提单)[:：]\s*(.+)"
        match1 = re.search(pattern1, text)
        if match1:
            work_item_name = match1.group(1).strip()
            return {
                "name": work_item_name,
                "description": f"通过飞书机器人@消息创建 - {work_item_name}"
            }
        
        cleaned_text = re.sub(r"@\w+\s*", "", text).strip()
        for keyword in create_keywords:
            cleaned_text = cleaned_text.replace(keyword, "").strip()
        cleaned_text = re.sub(r"^[:：\s]+", "", cleaned_text).strip()
        
        if cleaned_text:
            return {
                "name": cleaned_text,
                "description": f"通过飞书机器人@消息创建 - {cleaned_text}"
            }
        
        return {
            "name": "通过机器人创建的工作项",
            "description": "用户通过@机器人创建工作项，但未指定具体名称"
        }
    
    return None

def create_work_item(work_item_name, sender_user_key, description=None, subsys_key=None):
    token = get_plugin_token()
    
    # 获取subsys对应的值
    subsys_value = get_subsys_value(subsys_key)
    
    print(f"使用的Subsys Key: {subsys_key}, Value: {subsys_value}")
    
    url = f"{WORK_ITEM_CONFIG['api_base_url']}/{WORK_ITEM_CONFIG['project_key']}/work_item/create"
    # 使用配置中的管理员账户来创建工作项，避免权限问题
    
    headers = {
        "Content-Type": "application/json",
        "X-PLUGIN-TOKEN": token,
        "X-USER-KEY": sender_user_key  # 使用管理员身份创建
    }
    print(f"创建工作项请求信息:")
    print(f"URL: {url}")
    print(f"X-USER-KEY: {sender_user_key} (管理员身份)")
    print(f"实际请求用户: {sender_user_key}")
    print(f"X-PLUGIN-TOKEN: {token[:20]}...")
    field_value_pairs = [
        {
            "field_type_key": "select",
            "field_key": "field_b2f3c8",  # 所在项目：默认XP5产品化
            "field_value": {"value": "84nodd_bd"}
        },
        {
            "field_type_key": "select",
            "field_key": "field_1e63a1",  # Subsys类别:默认CST_QA
            "field_value": {"value": subsys_value}
        },
        {
            "field_type_key": "select",
            "field_key": "priority",  # 优先级:默认为B
            "field_value": {"value": "2"}
        },
        {
            "field_type_key": "multi_user",
            "field_key": "current_status_operator",  #执行人
            "field_value": [sender_user_key]
        },
        {
            "field_type_key": "multi_user",
            "field_key": "watchers",  # 关注人
            "field_value": [sender_user_key]
        }
    ]
    if description:
        enhanced_description = f"{description}\n\n创建者: {sender_user_key}"
        field_value_pairs.append({
            "field_key": "description",
            "field_value": enhanced_description
        })
    data = {
        "work_item_type_key": WORK_ITEM_CONFIG["work_item_type_key"],
        "name": work_item_name,
        "template_id": 3391112,
        "field_value_pairs": field_value_pairs
    }
    response = requests.post(url, headers=headers, json=data)
    print(f"响应状态码: {response.status_code}")
    print(f"响应内容: {response.text}")
    

    if  response.status_code == 200:
        result = response.json()

        work_item_id = result.get("data")
        work_item_info = {
            "work_item_id": work_item_id,
            "name": work_item_name,
            "web_url": f"https://project.feishu.cn/{WORK_ITEM_CONFIG['project_alias']}/issue/detail/{work_item_id}",
            "creator_info": f"由 {sender_user_key} 创建和负责"
        }
        return work_item_info
    else:
        return {"error": f"请求失败，状态码: {response.status_code}"}
