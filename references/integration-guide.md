---
type: internal-rules
description: 连连 B2C OpenAPI 集成指南（第 4 步加载）——认证三模式、签名/验签、环境、错误码、新旧路由
---

# 连连跨境 B2C OpenAPI 集成指南

> 第 4 步"确认认证模式"时加载。具体接口的 URL/参数/返回**一律以 `search_docs.py` 检索结果为准**，本文只讲全局规则。

## 1. API 体系与路由

| 体系 | 面向 | basePath 线索 | 认证模式 |
|------|------|--------------|---------|
| 用户 API（旧 v1） | 单商户直连：收款、入账、提现、余额、流水、汇率、KYC、币种账户、供应商付款、虚拟卡、贸易材料 | `/api/`、`/collection(s)/v1/`、`/supplier/v1/`、`/wallet...`、`/common/v1/` | 用户开发者 Basic 或 ERP Bearer |
| 平台 API（旧） | 电商平台：批量付款、账单支付、账户绑定 | `/api/mkt/`、`/api/v1/gateway/`、`/api/bill/` | 平台 Basic |
| LLG Payments（新 v2） | 电商平台资金下发（Disbursement） | `/payments/v2/` | 平台 Basic（单 token） |

**判定顺序**：先问"单商户 or 平台" → 平台再问"旧版平台 API or 新版 LLG Payments v2"。三套不可混用认证。

## 2. 环境

| 体系 | 沙箱 Base | 生产 Base |
|------|-----------|-----------|
| 用户 API 常规 | `https://gtest-open-api.lianlianpay-inc.com` | `https://global-open-api.lianlianpay.com` |
| 币种账户/供应商 | `https://global-api-sandbox.lianlianpay-inc.com` | `https://global-api.lianlianpay.com` |
| 旧版平台 API | `https://gtest-open-api.lianlianpay-inc.com` | `https://global-open-api.lianlianpay.com` |
| LLG Payments v2 | `https://global-api-sandbox.lianlianpay-inc.com/payments/v2` | `https://global-api.lianlianpay.com/payments/v2` |

> 每个接口 description 里带权威的 SANDBOX/PRODUCTION 全 URL，以检索结果为准。**默认只用沙箱**，生产地址需用户显式确认。所有请求必须走 HTTPS。

## 3. RSA 密钥生成

```bash
# 私钥（2048 位）
openssl genrsa -out rsa_private_key.pem 2048
# 转 PKCS#8（用于加签）
openssl pkcs8 -topk8 -inform PEM -in rsa_private_key.pem -outform PEM -nocrypt -out private_pkcs8.pem
# 导出公钥（X509，发给连连用于验签）
openssl rsa -in rsa_private_key.pem -pubout -out rsa_public_key.pem
```

开户：把 `developer_name` + `RSA 公钥` + `webhook_url`（可选）发送到 `dev_support@lianlianpay.com`。连连返回 `developerId`、`masterToken`/`master_token`、连连公钥（`LLP_RSA_PUB_KEY`）。**务必安全保管，绝不入库到代码仓库。**

## 4. 认证（Authorization 头）

三种模式，按体系选定，全程一致：

| 模式 | Header 格式 | 说明 |
|------|------------|------|
| 用户开发者 | `Authorization: Basic Base64(developerId:masterToken)` | `Base64.encode("developerId:masterToken")`。**冒号分隔后整体 Base64** |
| 第三方应用(ERP) | `Authorization: Bearer {access_token}` | OAuth2 授权码流程换取 access_token（详见 ERP 授权接口，用 `search` 查 `/authorize`/`/oauth`）。access_token 会过期，需用 refresh_token 续期 |
| 平台 | `Authorization: Basic {developer_master_token}` | 直接把连连下发的 master_token 作为 Basic 值（**不是** Base64(id:token)） |

用户 API 场景下，按人工对接口径先判断 `erp` vs `user`：
- 属于以下任一情况，推荐第三方应用 App 模式（`@auth mode=erp`）：有多个连连注册账户、现在一个账户但未来可能新增、ERP 对接
- 其他场景使用用户模式（`@auth mode=user`）

固定提问："是否属于以下任一情况：有多个连连注册账户、现在一个账户但未来可能新增、ERP 对接？如果是，使用第三方应用 App 模式；如果都不是，使用用户模式。"

平台 API / LLG Payments 体系使用 `@auth mode=platform`，不参与用户 API 的 `erp` / `user` 二选一。已有集成类存在时，以头部 `@auth` 为准，增量接入不得自动切换认证模式。

> 注意区分：用户/旧平台是 `Basic Base64(developerId:masterToken)`；LLG Payments 是 `Basic {master_token}`（单 token 直填）。生成代码时按 `@auth mode` 选对应分支。

### 4.1 第三方应用 App 授权流程（ERP）

选择 `@auth mode=erp` 时，API 调用使用 `Authorization: Bearer {access_token}`。生成业务接口代码前，先引导客户完成授权码流程。

授权 URL：
- 沙盒：`https://global.lianlianpay-inc.com/openapi/`
- 生产：`https://global.lianlianpay.com/openapi/`

授权参数：

| 参数 | 说明 | 必填 |
|------|------|------|
| `response_type` | 固定为 `code` | M |
| `client_id` | 申请第三方应用开发者账号时分配 | M |
| `state` | 随机字符串，建议每次随机，用于防 CSRF | O |
| `redirect_uri` | 授权回调地址，必须和申请第三方应用开发者账号时填写的一致 | M |
| `user_id` | ERP 用户 ID，用于区分 ERP 新老用户；老用户必传，新用户不传 | C |

示例（沙盒）：

```text
https://global.lianlianpay-inc.com/openapi/?response_type=code&client_id=WAvv4afyYRYb7B9pffTS&state=xyz&redirect_uri=https%3A%2F%2Fclient%2Eexample%2Ecom%2Fcb
```

授权回调：
- 成功：`https://client.example.com/cb?code=jjlunh7RjUEhjETKLa2i&state=xyz`
- 失败：`https://client.example.com/cb?error=access_denied&state=xyz`
- `code` 用于换取 token，有效期 10 分钟
- `error` 可能为 `invalid_request`、`unauthorized_client`、`access_denied`、`server_error`、`temporarily_unavailable`；`error_description` 非必填

换取 token：

```http
POST /token HTTP/1.1
Authorization: Basic <Base64.encode('client_id:client_secret')>
Content-Type: application/x-www-form-urlencoded

grant_type=authorization_code&code=<code>&redirect_uri=<urlencoded_redirect_uri>
```

Endpoint：
- 沙盒：`https://gtest-open-api.lianlianpay-inc.com/token`
- 生产：`https://global-open-api.lianlianpay.com/token`

成功响应：

```json
{
  "access_token": "b1YM90b3yBEquMh0kLXAEffOwjMGk5mb",
  "token_type": "bearer",
  "refresh_token": "e0BT97gfOmF2XyH1esCiPffBVRKnOG08",
  "user_id": "7Ph3b1ji3f1kHMC1ji3c3zx8M"
}
```

刷新 token：

```http
POST /token HTTP/1.1
Authorization: Basic <Base64.encode('client_id:client_secret')>
Content-Type: application/x-www-form-urlencoded

grant_type=refresh_token&refresh_token=<refresh_token>
```

换取/刷新失败时，可能返回 `invalid_request`、`invalid_client`、`invalid_grant`、`unauthorized_client`、`unsupported_grant_type`，或 HTTP 500/503 且包体为空。

## 5. 请求签名（加签）

为防重放，所有请求都要带 `LLPAY-Signature` 头，**有效期 5 分钟**：

```
LLPAY-Signature: t=<epoch_seconds>,v=<base64_signature>
```

**签名 payload 公式**（用 `&` 连接）：

```
HTTP_METHOD & URI & REQUEST_EPOCH & REQUEST_PAYLOAD [ & QUERY_STRING ]
```

| 字段 | 说明 |
|------|------|
| `HTTP_METHOD` | 大写方法：`POST`/`GET`/`PUT`/`DELETE` |
| `URI` | 请求路径（不含 host），如 `/api/mkt/balance` |
| `REQUEST_EPOCH` | Unix 秒级时间戳，与 `t` 一致 |
| `REQUEST_PAYLOAD` | 请求体 JSON 字符串；无 body 时为空 |
| `QUERY_STRING` | 可选，**整体 URL 编码**，如 `attr1%3Dvalue1%26attr2%3Dvalue2` |

**边界情况**（务必一致）：

```
# 有 body、无 query：
POST&/api/mkt/balance&1533715688&{"currency":"USD"}
# 无 body、有 query（注意 && 连续）：
GET&/collection/v1/wallets&1533715688&&currency%3DCNH
# body、query 都空（末尾单个 &）：
POST&/api/bankcard/query/list&1622716083&
```

签名：`v = BASE64(SHA256WithRSA.sign(payload, 商户私钥))`。

> ⚠️ query 参数值**不要预先 URL 编码**——客户端模板会对整个 query 串统一编码，预编码会导致双重编码、验签失败。

## 6. 响应验签

成功响应返回 `200`，响应头同样带 `LLPAY-Signature: t=resp_epoch,v=sign`。

**验签 payload**（更简单）：`RESPONSE_EPOCH & RESPONSE_BODY`

```
19879234&{"code":"000000","data":{"currency":"USD","balance":"12.25"}}
```

用**连连公钥**做 `SHA256WithRSA.verify`。模板已内置该流程。

## 7. Webhook 验签

与响应验签一致：从 `LLPAY-Signature` 取 `t`/`v`，payload = `t & 原始 body`，用连连公钥 `SHA256WithRSA.verify`。验签通过后按事件类型分发处理，返回 HTTP 200。

## 8. 幂等

所有 `POST`/`PUT`/`DELETE` 建议带幂等头，重复请求返回首次结果（5XX 除外）：

```
Idempotency-Key: <每次请求唯一 ID，如 UUID>
```

LLG Payments 用业务字段 `payment_client_id` 天然幂等；用户/平台 API 用 `Idempotency-Key` 头 + 业务订单号（如 `externalTransId`/`extOrderId`）。

## 9. 响应结构与错误码

成功：`{"code":"000000","data":{...}}`（部分接口 data 为分页对象 `{total, list}`）。
失败：`{"code":"<错误码>","message":"<描述>"}`。

| HTTP | 含义 |
|------|------|
| 200 | 成功 |
| 400 | 参数错误 |
| 401 | 认证失败或验签失败 |
| 402/403 | 已知业务错误 / 未授权 |
| 404 | 资源不存在 |
| 5XX | 系统错误（不可幂等重试） |

常见业务码：

| Code | 含义 | 处理 |
|------|------|------|
| 000000 | 成功 | — |
| 400001 | 缺少 LLPAY-Signature | 检查是否带签名头 |
| 400006 | 验签失败 | 检查 payload 拼接、私钥、时间戳 |
| 999995 | 参数无效 | `detail` 核对必填/格式 |
| 999999 | 系统繁忙 | 稍后重试 |
| 154008 | 余额不足 | 充值后重试 |
| 154011 | 币种不支持 | 检查 currency |
| 154014 | merchant_client_id/payeeId 不存在 | 先完成商户注册/绑定 |
| 154016 | 商户被禁止收款 | 联系连连 |

> 具体接口的专属错误码用 `search "错误码"` 或在该接口 `detail` 的 Response 描述里查。

## 10. 字段命名

连连字段统一**驼峰式**（`storeName`、`kycStatus`）。LLG Payments v2 部分字段为下划线式（`merchant_client_id`、`payment_client_id`、`request_id`）——以检索结果为准。

## 11. SDK（可选）

| 语言 | 安装 |
|------|------|
| Python | `pip install python-sdk-ewallet`（如可用） |
| Java | Maven 依赖（见连连开发者中心） |

本 skill 默认生成**零/少依赖**的自包含客户端（见 `assets/` 模板），不强制用官方 SDK。
