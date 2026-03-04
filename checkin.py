import os
import time
import requests
import subprocess

# =========================================
# WARP IP 切换模块
# =========================================
def mask_ip(ip_str):
    if not ip_str:
        return "未知 IP"
    ip_str = ip_str.strip()
    
    if ":" in ip_str:  # IPv6
        parts = ip_str.split(":")
        if len(parts) >= 3:
            return f"{parts[0]}:{parts[1]}:***:{parts[-1]}"
        return ip_str[:4] + "***" + ip_str[-4:]
        
    elif "." in ip_str:  # IPv4
        parts = ip_str.split(".")
        if len(parts) == 4:
            return f"{parts[0]}.{parts[1]}.***.{parts[3]}"
        return ip_str[:3] + "***" + ip_str[-3:]
        
    return ip_str[:4] + "***"

def rotate_warp():
    print("\n🔄 [IP切换] 正在重启 WARP 以更换 IP...")
    try:
        subprocess.run(["sudo", "warp-cli", "--accept-tos", "disconnect"], check=True, stdout=subprocess.DEVNULL)
        time.sleep(3)
        subprocess.run(["sudo", "warp-cli", "--accept-tos", "connect"], check=True, stdout=subprocess.DEVNULL)
        
        print("    -> 等待网络连接建立 (10秒)...")
        time.sleep(10)
        
        try:
            ip_check = subprocess.check_output(["curl", "-s", "--max-time", "5", "https://api.ip.sb/ip"], text=True).strip()
            print(f"    -> 新 IP 地址: {mask_ip(ip_check)}")
        except Exception:
            print("    -> (IP 查询超时，但底层连接通常已建立)")
            
    except Exception as e:
        print(f"⚠️ WARP 重启失败: {e}")
        print("    -> 将使用旧 IP 继续尝试...")

# =========================================
# 签到核心业务模块
# =========================================
class AcckSigner:
    def __init__(self, account_index, username, password):
        self.account_id = f"账号{account_index}"
        self.username = username
        self.password = password
        self.session = requests.Session()
        self.token = None
        
        self.headers = {
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 26_3_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/143.0.7499.151 Mobile/15E148 Safari/604.1",
            "Accept-Language": "zh-CN,zh-Hans;q=0.9"
        }

    def login(self):
        url = "https://api.acck.io/api/v1/user/login"
        headers = self.headers.copy()
        headers.update({
            "Content-Type": "application/json;charset=UTF-8",
            "Origin": "https://acck.io",
            "Referer": "https://acck.io/"
        })
        payload = {
            "username": self.username,
            "password": self.password
        }
        
        try:
            res = self.session.post(url, json=payload, headers=headers, timeout=10)
            data = res.json()
            
            if data.get("code") == 200:
                self.token = data.get("data", {}).get("token") or data.get("token")
                print(f"✅ [{self.account_id}] 登录成功！")
                return True
            else:
                print(f"❌ [{self.account_id}] 登录失败: {data.get('msg', '未知错误')}")
                return False
        except Exception as e:
            print(f"❌ [{self.account_id}] 登录请求异常: {e}")
            return False

    def check_status(self):
        """查询今日是否已经签到"""
        if not self.token: return False
        
        url = "https://sign-service.acck.io/api/acLogs/signStatus"
        headers = self.headers.copy()
        headers.update({
            "Authorization": self.token,
            "Referer": f"https://sign-service.acck.io/acbShop?token={self.token}"
        })
        
        try:
            res = self.session.get(url, headers=headers, timeout=10)
            data = res.json()
            
            # 根据抓包，未签到可能是 false，已签到是 true
            if data.get("code") == 200 and data.get("data") is True:
                return True
        except Exception:
            pass
        return False

    def check_in(self):
        if not self.token: return
            
        url = "https://sign-service.acck.io/api/acLogs/sign"
        headers = self.headers.copy()
        headers.update({
            "Authorization": self.token,
            "Content-Type": "application/json",
            "Origin": "https://sign-service.acck.io",
            "Referer": f"https://sign-service.acck.io/acbShop?token={self.token}"
        })
        
        try:
            res = self.session.post(url, headers=headers, json={}, timeout=10)
            data = res.json()
            
            if data.get("code") == 200:
                print(f"🎉 [{self.account_id}] 签到成功！")
            else:
                msg = data.get("msg", "未知")
                print(f"⚠️ [{self.account_id}] 签到失败或异常: {msg}")
        except Exception as e:
            print(f"⚠️ [{self.account_id}] 签到请求异常: {e}")

    def get_reward(self):
        if not self.token: return
            
        url = "https://sign-service.acck.io/api/users/getUserInfo"
        headers = self.headers.copy()
        headers.update({
            "Authorization": self.token,
            "Referer": f"https://sign-service.acck.io/acbShop?token={self.token}"
        })
        
        try:
            res = self.session.get(url, headers=headers, timeout=10)
            data = res.json()
            
            if data.get("code") == 200:
                jifen = data.get("data", {}).get("jifen", 0)
                # 与 UI 保持一致，使用 AC币
                print(f"💰 [{self.account_id}] 当前账户余额: {jifen} AC币")
            else:
                print(f"⚠️ [{self.account_id}] 获取余额失败: {data.get('msg')}")
        except Exception as e:
            print(f"⚠️ [{self.account_id}] 查询余额异常: {e}")

# =========================================
# 主程序
# =========================================
def main():
    accounts_env = os.environ.get("ACCOUNTS")
    if not accounts_env:
        print("❌ 未检测到 ACCOUNTS 环境变量，请配置。")
        return
        
    account_list = accounts_env.split(",")
    print(f"🚀 共检测到 {len(account_list)} 个待签到账号")
    
    for index, account_str in enumerate(account_list, start=1):
        if "----" not in account_str:
            continue
            
        username, password = account_str.split("----", 1)
        
        print(f"\n" + "="*40)
        print(f"▶️ 开始处理: 账号{index}")
        
        # 1. 切换 IP
        rotate_warp()
        
        # 2. 执行业务
        signer = AcckSigner(index, username, password)
        if signer.login():
            time.sleep(2)
            
            # 先检查是否已签到
            is_signed = signer.check_status()
            if is_signed:
                print(f"ℹ️ [{signer.account_id}] 今日已签到，跳过签到步骤。")
            else:
                signer.check_in()
                
            time.sleep(2)
            # 获取最终余额
            signer.get_reward()
            
        print(f"⏹️ 账号{index} 处理完毕")
        time.sleep(5) 

if __name__ == "__main__":
    main()
