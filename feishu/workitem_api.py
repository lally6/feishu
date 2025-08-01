import requests
import json
from config import WORK_ITEM_CONFIG
from user_api import get_plugin_token

def create_work_item(work_item_name, sender_user_key, description=None):
    token = get_plugin_token()
    if not token:
        return {"error": "无法获取插件访问凭证"}
    url = f"{WORK_ITEM_CONFIG['api_base_url']}/{WORK_ITEM_CONFIG['project_key']}/work_item/create"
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
        {
            "field_key": "owner",
            "field_type_key": "user",
            "field_value": user_key_to_use
        },
        {
            "field_type_key": "multi_user",
            "field_key": "current_status_operator",
            "field_value": [user_key_to_use]
        },
        {
            "field_type_key": "multi_user",
            "field_key": "watchers",
            "field_value": [user_key_to_use]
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
