# LinkBase 配置模块
# 自动获取服务器地址（优先级：环境变量 > 请求头 > 默认值）

import os
from fastapi import Request


def get_server_url(request: Request = None) -> str:
    """
    获取服务器地址（优先级：环境变量 > 请求头 > 默认值）
    
    使用场景：
    1. 环境变量：部署时显式指定（最高优先级）
    2. 请求头：自动检测（Caddy 反代时的 X-Forwarded-Host）
    3. 默认值：本地开发（http://localhost:8787）
    """
    # 1. 环境变量（最高优先级）
    env_url = os.environ.get("LINKBASE_SERVER_URL")
    if env_url:
        return env_url.rstrip("/")
    
    # 2. 请求头（次优先级）
    if request:
        # Caddy 反代时，X-Forwarded-Host 包含真实域名
        forwarded_host = request.headers.get("x-forwarded-host")
        if forwarded_host:
            # 判断是否使用 HTTPS（看 X-Forwarded-Proto）
            proto = request.headers.get("x-forwarded-proto", "https")
            return f"{proto}://{forwarded_host}"
        
        # 直接访问时，用请求基础 URL
        base_url = str(request.base_url)
        return base_url.rstrip("/")
    
    # 3. 默认值（本地开发）
    return "http://localhost:8787"