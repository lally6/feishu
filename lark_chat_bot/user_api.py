import requests
import json
from config import WORK_ITEM_CONFIG
from lark_client import get_client

def get_plugin_token():
    url = f"{WORK_ITEM_CONFIG['api_base_url']}/authen/plugin_token"
    headers = {"Content-Type": "application/json"}
    data = {
        "plugin_id": WORK_ITEM_CONFIG["plugin_id"],
        "plugin_secret": WORK_ITEM_CONFIG["plugin_secret"],
        "type": 0
    }
    response = requests.post(url=url, headers=headers, data=json.dumps(data))
    result = response.json()
    token = result.get("data", {}).get("token")
    print(f"✅ 插件Token获取成功: {token}")
    return token

def get_user_info_by_union_id(union_id: str) -> dict:
    """
    通过 union_id 获取用户完整信息
    返回 dict，包含 user_key、name_cn、name_en、email、avatar_url、out_id、status、username 等
    """
    if not union_id:
        return None
    try:
        token = get_plugin_token()
        url = f"{WORK_ITEM_CONFIG['api_base_url']}/user/query"
        headers = {
            "Content-Type": "application/json",
            "X-User-Key": WORK_ITEM_CONFIG["user_key"],
            "X-PLUGIN-TOKEN": token
        }
        data = {"out_ids": [union_id]}
        print(f"通过union_id查询用户: {union_id}")
        response = requests.post(url, headers=headers, json=data)
        result = response.json()
        if "data" in result and isinstance(result["data"], list) and result["data"]:
            user_info = result["data"][0]
            # 返回常用字段
            user_data = {
                "user_key": user_info.get("user_key"),
                "name_cn": user_info.get("name_cn"),
                "name_en": user_info.get("name_en"),
                "email": user_info.get("email"),
                "avatar_url": user_info.get("avatar_url"),
                "out_id": user_info.get("out_id"),
                "status": user_info.get("status"),
                "username": user_info.get("username"),
            }
            # print(f"✅ 获取成功: {user_data}")
            return user_data
    except Exception as e:
        print(f"❌ 查询用户信息异常: {str(e)}")
        return None
