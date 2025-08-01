import requests
import json
WORK_ITEM_CONFIG = {
    "plugin_id": "MII_6882E7C2CC660002",
    "plugin_secret": "29B9C2E3ED58F45891535379D9D23A86",
    "project_key": "6882edf03d69c2cef76ffab7",
    "project_alias": "ag3r0w",  # 项目别名，用于构建正确的工作项链接
    "user_key": "7506238763601756161",  # 默认用户key，现在由发送消息者动态替换
    "work_item_type_key": "issue",
    "api_base_url": "https://project.feishu.cn/open_api"
}

def get_user_info(token):
    """
    使用飞书开放平台接口查询用户信息
    """
    # 接口URL
    url = "https://project.feishu.cn/open_api/user/query"
    
    # 请求头 - 需要根据实际情况配置认证信息
    headers = {
        "Content-Type": "application/json",
        # "Authorization": "Bearer YOUR_ACCESS_TOKEN",  # 如果需要认证，请添加
        "X-User-Key": "7506238763601756161",  # 如果使用用户身份，请添加
        "X-Plugin-Token": token  # 如果使用插件身份，请添加
    }
    
    # 请求体 - 使用你提供的 out_id
    payload = {
        "out_ids": ["on_947682adfc01a95fdcb40a1e22b5a323"]
    }
    

    # 发送POST请求
    response = requests.post(url, headers=headers, json=payload)
    
    # 检查响应状态
    result = response.json()
    print(json.dumps(result, indent=2, ensure_ascii=False))



def get_token():

    url = "https://project.feishu.cn/open_api/authen/plugin_token"
    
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
        



if __name__ == "__main__":
    token = get_token()
    print(f"获取到的插件Token: {token}")
    print("=== 使用 out_id 查询用户信息 ===")
    get_user_info(token)
    
    print("\n" + "="*50 + "\n")
    
    # 其他示例用法
    print("=== 其他查询方式示例 ===")
    
    # 使用 user_keys 查询示例（注释掉，需要时可取消注释）

    # print("使用 user_keys 查询：")
    # get_user_info_by_user_keys(["7012514555133xxxx"])
    
    # 使用 emails 查询示例（注释掉，需要时可取消注释）
    # print("使用 emails 查询：")
    # get_user_info_by_emails(["user@example.com"])
