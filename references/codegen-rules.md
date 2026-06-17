---
type: internal-rules
description: 代码生成规范（第 6 步加载）——Java + Python，三认证模式，跨平台
---

# 代码生成规范

> 第 6 步"生成对接代码"时加载。覆盖 Java 与 Python 两种语言。

## 1. 代码组织

### Java
```
{src/main/java}/{package}/b2c/
├── B2cApiClient.java          ← 基于 assets/B2cApiClient.java.template，不可改加签/验签流程
├── B2cApiIntegration.java     ← 业务方法（含 @env/@auth/@apis 头注释）
├── B2cErpAuthService.java     ← ERP 模式需要：授权 URL / code 换 token / refresh token
├── B2cWebhookHandler.java     ← 无 Spring Web 时：纯 Java，方法 handleWebhook(signature, body)
├── B2cWebhookController.java  ← 有 Spring Web 时：@RestController + @PostMapping
├── request/                   ← 请求参数类
└── response/                  ← 响应参数类
```

### Python
```
{pkg}/b2c/
├── b2c_api_client.py          ← 基于 assets/b2c_api_client.py.template
├── b2c_api_integration.py     ← 业务方法（含 @env/@auth/@apis 头注释）
├── b2c_webhook_handler.py     ← Webhook 验签 + 分发
├── requests_models.py         ← dataclass 请求模型（可选）
└── responses_models.py        ← dataclass 响应模型（可选）
```

**生成位置**：Java 探测 `src/main/java`；Python 探测包根。找不到时询问用户。

**集成类头部标记块**（持久化，便于增量接入与免重复探测）：
```
@env  lang=java, http=okhttp4, json=fastjson, junit=4, java=1.8
@auth mode=user           # user | erp | platform
@apis balance,accountFlow,supplierPay
```

## 2. B2cApiClient 规则（核心，不可重写）

严格基于 `assets/` 模板，仅替换包名/占位符。客户端封装了**三种认证 + 加签 + 验签**，调用方只管业务：
- `client.get(path)` / `client.get(path, queryParams)`
- `client.post(path, bodyJson)`
- `client.put(path, bodyJson)` / `client.delete(path[, bodyJson])`
- 认证模式由构造参数 `authMode`（`user`/`erp`/`platform`）决定，**与 `@auth` 一致**
- 同一次接入的接口如果来自不同 host/baseUrl，生成多个 `B2cApiClient` 实例（如 `regularClient`、`supplierClient`），通过构造函数注入各自 baseUrl；不得把不同 host 强行合并到一个 `LLP_BASE_URL`

模板中的 execute（加签→请求→验签）流程**不可拆分、简化或重写**。OkHttp 3.x/4.x 的 `RequestBody.create` 参数顺序差异见第 7 节。

### ERP 授权代码生成

当 `@auth mode=erp` 时，除业务接口外生成 `B2cErpAuthService` 或等价模块：
- `buildAuthorizeUrl(clientId, redirectUri, state, userId)`：拼接授权 URL；沙盒 `https://global.lianlianpay-inc.com/openapi/`，生产 `https://global.lianlianpay.com/openapi/`
- `exchangeCodeForToken(code, redirectUri)`：`POST /token`，`grant_type=authorization_code`
- `refreshToken(refreshToken)`：`POST /token`，`grant_type=refresh_token`
- token 请求使用 `Authorization: Basic Base64(client_id:client_secret)` 和 `Content-Type: application/x-www-form-urlencoded`
- `client_id`、`client_secret`、`redirect_uri`、`access_token`、`refresh_token` 从环境变量或配置读取；不得硬编码
- 业务 API 调用的 token 使用 `access_token`；Java 可优先读 `LLP_ACCESS_TOKEN`，并通过 `new B2cApiClient(baseUrl, "erp", "", accessToken, privateKey, llPublicKey, null)` 构造客户端
- 回调处理必须校验 `state`；失败回调要输出 `error`、`error_description`，成功回调提示 `code` 仅 10 分钟有效

## 3. 传参规则

- 参数名/类型/必填性/枚举值**全部来自 `search_docs.py` 检索结果**，文档没有的不加
- 必填参数在方法入口做非空校验（Java 抛 `IllegalArgumentException` + 中文信息；Python 抛 `ValueError`）
- 字段描述中出现"为空时必填"、"必填"、"二选一"、"至少一组"等条件必填语义时，业务方法必须实现对应组合校验，不能只依赖 `Required` 列表
- path 参数（`{payeeBankAccountId}`）作为方法入参拼接到 URL
- query 参数：Java 用 `List<String>` + `String.join("&", ...)`；Python 用 `"&".join(...)`。**值不要预编码**（client 整体编码）
- body：用请求类/`dataclass` 序列化为 JSON（fastjson / json），不要手拼 JSON 字符串
- 传参优先级：检索到的具体接口 `detail` > 体系通用规则 > 本规范

## 4. 返回值处理

- 业务方法解析 `data` 字段后返回；响应类**只含 data 内业务字段**，不要包 code/message/data 外层
- 响应类必须包含文档 data 内定义的**所有**字段
- `code != "000000"`（或 HTTP 非 2xx）时抛异常或返回错误信息，带上 code+message

### 分页响应
列表类接口 data 形如 `{total, list}`（对象，**不是数组**）：先取 `data`，再取 `list`/`total`。注意字段名以 `detail` 为准（可能 `list`/`resultList`、`total`/`totalSize`）。

## 5. 日志（每个业务方法必须）

```
// Java
System.out.println("[B2C] " + method + " " + url + " req=" + body);
System.out.println("[B2C] " + url + " resp=" + respBody);
```
```python
# Python
print(f"[B2C] {method} {url} req={body}")
print(f"[B2C] {url} resp={resp_body}")
```

## 6. 防御性编码

- NPE/None 防御：JSON 取值判空、链式中间判空、集合用前判空、`data` 判空
- JSON：Java 统一一种库（优先 fastjson，其次 Jackson/Gson，按 `@env`）；Python 用标准库 `json`
- BASE_URL：默认沙箱；通过环境变量/配置注入，不硬编码生产
- 多 host 接口：每个 host 使用独立 baseUrl 配置；方法调用按接口所属 host 选择对应 client
- 凭证/私钥：从环境变量读取（`LLP_DEVELOPER_ID`、`LLP_TOKEN`、`LLP_PRIVATE_KEY`、`LLP_PUBLIC_KEY`），模板已内置
- **Java 版本**：若 `@env` 为 Java 8，禁用 `String.repeat()`、`List.of()`、`Map.of()`、`var`，改用 `Arrays.asList()`、`new HashMap<>()`、显式类型

## 7. 语言/库兼容

| 情况 | 处理 |
|------|------|
| OkHttp 4.x | `RequestBody.create(String, MediaType)`（模板默认） |
| OkHttp 3.x | 改为 `RequestBody.create(MediaType, String)` |
| 无 OkHttp | 用模板里的 `HttpURLConnection` 执行器（零依赖） |
| 无 Spring Web | Webhook 用纯 Java 类，注释给出 Spring MVC 集成示例 |
| Python 无 requests | 用模板内置 `urllib` 执行器（零依赖） |

## 8. Webhook 接收端

- 独立类/模块，与集成类同包
- 连连公钥一次性初始化
- 验签：取 `LLPAY-Signature` 的 `t`/`v` → `payload = t + "&" + body` → SHA256WithRSA verify（连连公钥）
- 按事件类型分发（switch/if-else），各分支 `// TODO: 业务逻辑`
- 返回 HTTP 200
- **不生成联调测试**（验证方式：编译/语法通过即可，方向是连连回调商户，无法主动调沙箱验证）

## 9. 增量接入（集成类已存在时）

1. 解析头部 `@apis`，得到已接入接口
2. 与本次需求求差集，告知"已接入 X 个，本次新增 Y 个：{列表}"
3. 只生成差异部分的方法与 request/response 类；已有方法不动
4. 新方法追加到集成类"业务方法"区末尾；更新 `@apis`
5. 认证模式以 `@auth` 为准，不得切换

## 10. 编译/语法检查

1. 生成后全量检查（Java 编译 / Python `py_compile` 或 IDE 诊断）
2. 优先补 import；`cannot find symbol`/`NameError` 逐个排查；第三方库缺失加依赖注释
3. 修复后重新全量检查至零错误

## 11. 文件写入策略

- 小文件（≤100 行，如 request/response POJO）：一次写完
- 多个独立小文件：并行写
- 大文件（>100 行）：分段写，切割点在方法之间 / 内部类之前 / 大段注释之前；不要在方法体中间断开

## 12. 常见错误速查

| 错误 | 正确做法 |
|------|---------|
| "对接供应商付款"就生成全部供应商接口 | 只生成用户要求的接口 |
| 响应类含 code/message/data | 只含 data 内业务字段 |
| 手拼 query 且不编码 | List/join，编码交给 client |
| query 值预先编码后再传 client | 不要预编码（双重编码会验签失败） |
| 认证模式中途切换 | 以 `@auth mode` 全程一致 |
| 重写 client 加签/验签 | 严格用模板 |
| Java 8 用 `var`/`List.of` | 用显式类型/`Arrays.asList` |
| 假定 Windows 路径/命令 | 先判 OS，给对应命令 |
