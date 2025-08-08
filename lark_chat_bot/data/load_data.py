"""
数据加载模块
用于从YAML文件中加载配置数据
"""
import os
from typing import Optional

# 尝试导入yaml，如果失败则提供备用方案
try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False
    print("警告: 未安装yaml模块，无法加载配置文件")


def _load_yaml_data(file_path: str) -> dict:
    """加载YAML数据的内部函数"""
    if not HAS_YAML:
        raise ImportError("yaml模块未安装，无法加载配置文件")
    
    try:
        with open(file_path, 'r', encoding='utf-8') as file:
            return yaml.safe_load(file)
    except Exception as e:
        raise Exception(f"加载YAML文件失败: {e}")


def get_subsys_value(key: str) -> Optional[str]:
    """
    根据key获取Subsys对应的值
    
    Args:
        key: Subsys的键名
        
    Returns:
        str: 对应的值，如果未找到则返回默认值
    """
    try:
        # 获取data.yaml文件路径
        current_dir = os.path.dirname(os.path.abspath(__file__))
        data_file_path = os.path.join(current_dir, 'data.yaml')
        
        # 加载数据
        data = _load_yaml_data(data_file_path)
        subsys_data = data.get('Subsys', {})
        
        # 如果key为空或None，返回默认值
        if not key:
            return subsys_data.get('default')
        
        # 首先查找具体的key
        if key in subsys_data:
            print(f"找到Subsys key '{key}' 对应的值: {subsys_data[key]}")
            return subsys_data[key]
        
        # 如果没找到具体的key，返回默认值
        default_value = subsys_data.get('default')
        if default_value:
            print(f"未找到key '{key}' 对应的值，使用默认值: {default_value}")
            return default_value
        
        print(f"警告: 未找到key '{key}' 对应的值，且没有默认值")
        return None
        
    except Exception as e:
        print(f"错误: 获取Subsys值失败 - {e}")
        return None


def get_all_subsys() -> dict:
    """
    获取所有Subsys数据
    
    Returns:
        dict: 所有Subsys数据
    """
    try:
        current_dir = os.path.dirname(os.path.abspath(__file__))
        data_file_path = os.path.join(current_dir, 'data.yaml')
        
        data = _load_yaml_data(data_file_path)
        return data.get('Subsys', {})
    except Exception as e:
        print(f"获取所有Subsys数据失败: {e}")
        return {}


def detect_subsys_from_message(text: str) -> str:
    """
    从消息文本中检测Subsys类型
    根据消息文本中是否包含subsys key来进行检测
    
    Args:
        text: 消息文本内容
        
    Returns:
        str: 检测到的subsys key，如果未检测到则返回'default'
    """
    if not text:
        return 'default'
    
    try:
        # 从配置文件中读取所有subsys key
        current_dir = os.path.dirname(os.path.abspath(__file__))
        data_file_path = os.path.join(current_dir, 'data.yaml')
        
        data = _load_yaml_data(data_file_path)
        subsys_data = data.get('Subsys', {})
        
        text_lower = text.lower()
        
        # 检查消息文本中是否包含任何subsys key
        for subsys_key in subsys_data.keys():
            if subsys_key != 'default' and subsys_key.lower() in text_lower:
                print(f"从消息中检测到Subsys类型: {subsys_key}")
                return subsys_key
        
        # 如果没有匹配到任何subsys key，返回default
        default_key = 'default'
        print(f"未从消息中检测到特定Subsys类型，返回默认值: {default_key}")
        return default_key
        
    except Exception as e:
        print(f"检测Subsys类型失败: {e}，返回默认值: default")
        return 'default'
