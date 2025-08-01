import requests
import json
from datetime import datetime, timezone, timedelta

def get_plugin_token():
    """获取插件访问凭证"""
    # 接口地址（基于工作项链接的域名）
    url = "https://project.feishu.cn/open_api/authen/plugin_token"
    
    # 请求头
    headers = {
        "Content-Type": "application/json"
    }
    
    # 请求体（替换为你的插件实际信息）
    data = {
        "plugin_id": "MII_6882E7C2CC660002",  # 替换为你的插件ID
        "plugin_secret": "29B9C2E3ED58F45891535379D9D23A86",  # 替换为你的插件密钥
        "type": 1  # 可选，默认0返回plugin_access_token
    }
    
    # 发送请求
    response = requests.post(
        url=url,
        headers=headers,
        data=json.dumps(data)
    )
    
    print("=== 获取Token ===")
    print(f"状态码: {response.status_code}")
    print(f"响应内容: {response.text}")
    
    if response.status_code == 200:
        try:
            result = response.json()
            # 检查错误码
            error_code = result.get("error", {}).get("code", -1)
            if error_code == 0:
                # 获取成功，凭证在result["data"]["token"]中
                data = result.get("data", {})
                token = data.get("token")
                expire_time = data.get("expire_time")
                
                print("=== 获取成功 ===")
                print("plugin_access_token:", token)
                print("expire_time:", expire_time, "秒")  # 有效期（秒）
                
                return token
            else:
                error_msg = result.get("error", {}).get("msg", "未知错误")
                print("获取失败：", error_msg)
                return None
        except json.JSONDecodeError as e:
            print(f"JSON解析错误: {e}")
            print("响应不是有效的JSON格式")
            return None
    else:
        print("请求失败，状态码：", response.status_code)
        return None

def create_work_item(token):
    """使用token创建工作项"""
    # 替换为实际的project_key
    project_key = "6882edf03d69c2cef76ffab7"
    url = f"https://project.feishu.cn/open_api/{project_key}/work_item/create"
    headers = {
        "Content-Type": "application/json",
        "X-PLUGIN-TOKEN": token,  # 使用插件身份凭证
        "X-USER-KEY": "7506238763601756161"  # 你的用户key
    }
    
    # 使用当天日期作为默认截至日期
    date_timestamp = get_date_timestamp()  # 不传参数，使用当天日期
    today = datetime.now()
    print(f"计算的时间戳: {date_timestamp} ({today.year}年{today.month}月{today.day}日 - 当天日期)")
    
    data = {
        "work_item_type_key": "issue",
        "name": "测试创建的工作项3",  # 工作项名称
        "template_id": 3391121,
        "field_value_pairs": [
            # {
            #     "field_type_key": "select",
            #     "field_key": "priority",
            #     "field_value": {
            #         "value": "2"  
            #     }
            # },
            {
                "field_type_key": "select",
                "field_key": "field_b2f3c8", 
                "field_value": {
                    "value": "84nodd_bd" 
                }
            },
            {
                "field_type_key": "select",
                "field_key": "field_1e63a1", 
                "field_value": {
                    "value": "_nlltrcyt" 
                }
            },
            {
                "field_type_key": "date",
                "field_key": "field_f0f50d", 
                "field_value": date_timestamp  # 直接传入数字时间戳
            },
            {
                "field_type_key": "multi_select",
                "field_key": "field_a4178a", 
                "field_value": [
                    {
                        "value": "lasuu2gps" 
                    },
                    {
                        "value": "3jhagr0bs" 
                    }
                ]
            },
            {
                "field_type_key": "multi_select",
                "field_key": "field_1af32d", 
                "field_value": [
                    {
                        "value": "90oh1i6_p" 
                    },
                    {
                        "value": "d1zbfo4tg" 
                    }
                ]
            },
            {
                "field_key": "owner",
                "field_type_key": "user",
                "field_value": "7506238763601756161"
            },
            {
                "field_type_key": "multi_user",
                "field_key": "current_status_operator", 
                "field_value": [
                     "7506238763601756161"   
                ]
            }
        ]
    }
    
    response = requests.post(url, headers=headers, json=data)
    
    print("\n=== 创建工作项 ===")
    print(f"状态码: {response.status_code}")
    print(f"响应内容: {response.text}")
    
    # 安全地处理JSON响应
    try:
        result = response.json()
        print("JSON响应:", result)
        return result
    except requests.exceptions.JSONDecodeError as e:
        print(f"JSON解析错误: {e}")
        print("响应不是有效的JSON格式")
        return None


def get_date_timestamp(days_offset=0, year=None, month=None, day=None):
    if year is not None and month is not None and day is not None:
        # 使用指定的年月日
        target_date = datetime(year, month, day, 0, 0, 0, tzinfo=timezone.utc)
    else:
        # 使用今天 + 偏移天数
        today = datetime.now()
        target_date = today + timedelta(days=days_offset)
        target_date = datetime(target_date.year, target_date.month, target_date.day, 0, 0, 0, tzinfo=timezone.utc)
    
    timestamp_ms = int(target_date.timestamp() * 1000)
    return timestamp_ms

# 调试版本 - 逐步测试每个接口
if __name__ == "__main__":
    
    # 1. 先获取token
    print("\n步骤1: 获取token...")
    token = get_plugin_token()
    print(token)
    print("\n步骤2: 创建工作项...")
    result = create_work_item(token)
    print(result)
