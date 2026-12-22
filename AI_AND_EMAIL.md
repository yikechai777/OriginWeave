# DeepSeek 与账户邮件

## AI

官方接口 `https://api.deepseek.com/chat/completions`，模型 `deepseek-flash`。
实现产品问答流式输出、护照翻译、语义检查；失败时不自动重复付费调用。
翻译不能修改 GTIN、批次、日期、数字、机构名称或 JSON 结构。
翻译缓存包含供应商、模型和提示词版本，真实 AI 不会复用模拟翻译。

2026-11-21 核对官方价格，按高峰未命中缓存输入 $0.30/百万 token、
输出 $1.20/百万 token 保守预留。上线初始每日上限 $0.10，另有 100000 token 单位限制。
预留以输入字节数加协议余量计算，不是实际 token 或供应商账单，失败调用不退回预留。
价格变化后应同步更新配置。参考：https://api-docs.deepseek.com/quick_start/pricing/

密钥只存服务器私有目录的 `deepseek_api_key`，通过 Docker secret 挂载给 API。
不写入浏览器、镜像、公开环境变量或版本库。运营端展示模型、预算和调用记录。

## 邮件

注册激活、绑定邮箱、找回密码仍使用 8 位一次性验证码，有效期 10 分钟。
同地址 60 秒重发间隔，每小时 5 次；同 IP 每小时 20 次；新增全站小时和每日限额。
邮件与账户、验证码在同一事务中入队，验证码使用专门用途派生的 Fernet 密钥加密。
最多 5 次发送尝试，退避间隔 15、30、60、120 秒；过期、已使用及被新请求替换的邮件取消。
发送成功、失败或取消后清除加密验证码，运营记录不展示邮箱和验证码。
提供 HTML 与纯文本模板，登录页展示重发及过期倒计时，并明确提示内部测试模式。

SMTP 接受不代表进入收件箱。SMTP 接受后、数据库提交前崩溃时可能重复发送同一验证码，
验证码仍只能消费一次。数据库备份必须保管对应 `auth_code_secret`；轮换后未消费验证码及待发密文失效。
正式 SMTP 必须开启 TLS，只有明确开启内部测试模式才允许私有 Mailpit 的无 TLS 连接。

## 开启外部邮件

无需换服务器。准备自己控制的域名，选择邮件服务。本项目支持标准 SMTP。
以 Resend 为例：

1. 添加实际拥有的域名或发信子域名，在域名 DNS 面板添加服务商给出的 SPF、DKIM 记录并验证。
2. 选定发信地址，创建发送凭据，将凭据放服务器私有目录的 `smtp_password`，权限 `600`。
3. 在 `.env.services` 设置实际 `SMTP_FROM`，并设置以下官方参数：

```dotenv
EMAIL_TEST_MODE=false
SMTP_HOST=smtp.resend.com
SMTP_PORT=587
SMTP_USERNAME=resend
SMTP_STARTTLS=true
SMTP_SSL=false
```

发信地址必须使用已验证域名。官方文档：
https://resend.com/docs/send-with-smtp
https://resend.com/docs/dashboard/domains/introduction

4. 用完整 Compose 命令重建 API 和邮件 worker 的容器，无需重建镜像。
5. 用自己控制的真实收件邮箱验收注册、重发、激活、登录、忘记密码、重置后旧会话失效。
   检查垃圾邮件及服务商投递记录，不能只看 SMTP 接受数量。

尚未开通外部服务时保持 `EMAIL_TEST_MODE=true` 和 Mailpit。
内部测试箱只绑定服务器 `127.0.0.1:8025`，管理员通过 SSH 转发访问，不要开放成公共收码页面。

## 现有 IP 站点运维

```sh
cd /home/ubuntu/OpenDPP
sudo docker compose --project-name originweave-ip \
  --env-file .env.ip-demo --env-file .env.sepolia --env-file .env.services \
  -f compose.ip-demo.yml -f compose.sepolia-demo.yml -f compose.services.yml \
  up -d --no-deps --wait api email-worker
```

升级代码先备份、构建镜像并执行迁移 `e130_email_delivery`，再更新容器。
始终使用相同项目名及完整叠加配置，保留 Sepolia 和邮件 worker 设置。

公开 `/api/auth/email/config` 只返回模式和静态配置状态。
`/api/operations/email-status` 和 `/api/operations/ai-usage` 仅限已验证邮箱的管理员。
`configured` 不代表已实际投递，需要真实收码验收。待处理邮件长期不下降时检查 worker 和脱敏日志。
日志不记录 SMTP 原始响应、验证码、完整邮箱或 AI 请求正文。
