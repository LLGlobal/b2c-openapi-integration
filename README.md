# 连连 B2C OpenAPI — 文档检索与集成 Skill

> 一句话说明对接目标，生成带认证、签名、验签的 Java / Python 对接代码。

这是一个面向连连跨境 **B2C OpenAPI** 对接的 AI Skill。它可以离线检索内置接口文档，帮助开发者确认 API 体系、认证模式、请求参数、响应字段、错误码，并生成可运行的 Java / Python 集成代码。

适用于 **Kiro**、**Claude Code**、**Cursor**、**GitHub Copilot**、**Codex** 等支持 [Agent Skills](https://agentskills.io) 的工具。

## 为什么需要这个 Skill

| 传统 API 对接 | 使用本 Skill |
| --- | --- |
| 手动翻大量接口文档 | 直接描述业务目标 |
| 自己判断 User API / Platform API / LLG Payments | Skill 按场景路由到对应体系 |
| 手写 Basic / Bearer 认证、RSA 加签、响应验签 | `B2cApiClient` 模板内置认证、签名、验签 |
| 容易漏必填字段、枚举、错误码 | 参数和响应严格来自本地 specs 检索结果 |
| 多接口、多 host 容易混用 baseUrl | 规则要求按接口 host 拆分 client |
| ERP / 第三方应用授权流程容易断点 | 内置授权 URL、code 换 token、refresh token 生成规则 |

## 核心能力

- **离线检索**：基于本地 `references/specs/*.json` 的 BM25 检索，无需网络，无需第三方 Python 包。
- **中文友好**：支持中文关键词，如付款、收款人、提现、余额、入账、批量付款、账单支付、虚拟卡、签名。
- **API 体系判断**：覆盖 User API、Platform API、LLG Payments v2。
- **三种认证模式**：用户开发者 Basic、第三方应用 App / ERP Bearer、平台 Basic。
- **ERP 授权辅助**：支持生成授权 URL、处理回调 code、换取 access_token、刷新 refresh_token 的代码骨架。
- **Java / Python 代码生成**：生成 `B2cApiClient`、业务方法、请求/响应类和可选 Webhook 验签处理。
- **增量接入**：通过 `@env` / `@auth` / `@apis` 标记识别已有接口，只追加新增能力。
- **跨平台命令**：Windows、macOS、Linux 均可使用。

## 工作流程

1. **描述业务目标**  
   例如：“我要对接入账查询和查询批量付款结果，用 Java。”

2. **确认 API 体系和认证模式**  
   Skill 会先判断是 User API、Platform API 还是 LLG Payments v2。

   User API 场景下，按人工对接口径判断 `erp` / `user`：
   - 有多个连连注册账户、现在一个账户但未来可能新增、ERP 对接：推荐第三方应用 App 模式，即 `@auth mode=erp`
   - 其他场景：使用用户模式，即 `@auth mode=user`

3. **检索精确接口**  
   使用 `scripts/search_docs.py` 获取接口路径、沙箱/生产地址、参数和响应结构。

4. **生成代码**  
   基于 `assets/` 模板生成 Java / Python 对接代码。凭证、私钥、token 均通过环境变量或配置注入，不硬编码。

5. **本地验证和可选联调**  
   先保证语法/编译通过；只有在用户明确要求且提供有效沙箱凭证时，才执行沙箱联调。

## API 覆盖范围

| 体系 | 面向对象 | 覆盖内容 |
|------|----------|----------|
| **User API** (v1) | 单商户或 ERP 代商户对接 | 收款、入账、提现、余额、资金流水、汇率、KYC、币种账户、供应商付款、虚拟卡、贸易材料 |
| **Platform API** (v1) | 平台/服务商 | 批量付款、账单支付、账户绑定 |
| **LLG Payments** (v2) | 电商平台资金下发 | 商户注册、用户注册、资金下发、平台余额 |

所有请求均使用统一的 `LLPAY-Signature`（SHA256WithRSA，RSA 2048）。写操作建议使用 `Idempotency-Key` 或接口指定的业务幂等字段。

## 目录结构

```text
b2c-openapi-integration/
├── SKILL.md                       # Skill 入口：触发词、边界、执行流程、红线
├── README.md                      # 当前说明文档
├── LICENSE                        # MIT
├── package.json + bin/install.js  # npx 安装器
├── scripts/
│   └── search_docs.py             # 离线 BM25 检索引擎
├── references/
│   ├── integration-guide.md       # 认证、签名、环境、ERP 授权、错误码、路由
│   ├── codegen-rules.md           # Java / Python 代码生成规则
│   ├── test-rules.md              # 沙箱联调测试规则
│   └── specs/*.json               # API 规格数据
└── assets/
    ├── B2cApiClient.java.template
    ├── B2cIntegrationExample.java.template
    ├── b2c_api_client.py.template
    ├── b2c_integration_example.py.template
    └── webhook/
        ├── webhook_handler_java.java.template
        └── webhook_handler_python.py.template
```

## 安装方式

### 方式一：npx

```bash
# 直接从 GitHub 安装
npx github:LLGlobal/b2c-openapi-integration            # 自动识别工具
npx github:LLGlobal/b2c-openapi-integration claude     # 安装到 ~/.claude/skills/
npx github:LLGlobal/b2c-openapi-integration kiro       # 安装到 .kiro/skills/
npx github:LLGlobal/b2c-openapi-integration cursor     # 安装到 .cursor/skills/
npx github:LLGlobal/b2c-openapi-integration codex      # 安装到 ~/.codex/skills/
npx github:LLGlobal/b2c-openapi-integration copilot    # 安装到 .github/skills/
```

如果后续发布到 npm，也可以使用：

```bash
npx b2c-openapi-integration
```

### 方式二：手动复制

将整个 `b2c-openapi-integration/` 目录复制到目标工具的 skills 目录：

| AI 工具 | Skills 路径 |
|---------|-------------|
| Kiro | `.kiro/skills/b2c-openapi-integration` |
| Claude Code | `~/.claude/skills/b2c-openapi-integration` |
| Cursor | `.cursor/skills/b2c-openapi-integration` |
| Codex CLI | `~/.codex/skills/b2c-openapi-integration`，或项目级 `.codex/skills/...` |
| GitHub Copilot | `.github/skills/b2c-openapi-integration` |

安装后，在 AI 工具中直接描述对接目标即可。

## 使用示例

### 对话式使用

| 用户输入 | Skill 行为 |
|----------|------------|
| “我要对接供应商付款，用 Java。” | 检索供应商付款接口并生成 Java 签名调用代码 |
| “我要查入账记录和批量付款结果。” | 匹配对应 User API 接口，识别多 host，生成对应 client |
| “我是 ERP 对接，有多个连连账户。” | 推荐第三方应用 App 模式，生成授权和 Bearer token 调用规则 |
| “LLPAY-Signature 怎么验签？” | 输出响应 / Webhook 验签逻辑 |
| “999995 是什么错误？” | 检索错误码说明和排查建议 |

### 手动检索

```bash
# 中文关键词
python scripts/search_docs.py search "入账 查询" 5
python scripts/search_docs.py search "查询批量付款结果" 5

# 英文关键词
python scripts/search_docs.py search "supplier payout" 5

# 列出某个体系的接口
python scripts/search_docs.py list "LLG Payments v2"

# 查看精确接口详情
python scripts/search_docs.py detail "用户资金提现"
```

## 什么时候用本 Skill，什么时候看在线文档

| 场景 | 推荐 |
|------|------|
| 离线环境、受限网络、需要生成代码模板 | 使用本 Skill |
| 需要确认最新线上合同、最新字段变动、实时沙箱操作 | 以连连开放平台在线文档为准 |

> 本仓库内置 specs 是一个时间点快照。最终生产对接前，应以官方在线文档和客户经理/技术支持确认结果为准。

## 环境要求

- **检索**：Python 3.6+，仅使用标准库。
- **Java 生成代码**：默认零依赖 HTTP 实现，使用 JDK `HttpURLConnection`；RSA 使用 JDK。
- **Python 生成代码**：HTTP 使用标准库 `urllib`；RSA 签名/验签使用 `cryptography`。

## 设计说明

- **文档驱动**：所有接口路径、参数、响应字段必须来自 `search_docs.py` 检索结果。
- **安全默认**：凭证、私钥、token 只读环境变量或配置，不写死到代码。
- **沙箱优先**：默认使用沙箱地址，生产地址必须用户明确确认。
- **多 host 安全**：同一次接入多个接口时，如果 host 不同，生成多个 client 实例。
- **不自动开通账号**：测试开发者账号、client_id、client_secret、masterToken 等仍需人工申请或由客户提供。

## 支持

- 技术支持：dev_support@lianlianpay.com

---

# English Version

# LianLian B2C OpenAPI — Docs Search & Integration Skill

> One sentence in, a signed, runnable cross-border integration out.

This is an AI-native integration skill for the LianLian cross-border **B2C OpenAPI**. It searches bundled API specs offline and helps developers identify the API system, authentication mode, request parameters, response fields, error codes, and runnable Java / Python integration code.

Compatible with **Kiro**, **Claude Code**, **Cursor**, **GitHub Copilot**, **Codex**, and other [Agent Skills](https://agentskills.io)-compatible tools.

## Why This Skill

| Traditional API integration | This Skill |
| --- | --- |
| Read long API documents manually | Describe the business goal in one sentence |
| Guess User API / Platform API / LLG Payments | Routes requests to the right API system |
| Hand-write Basic / Bearer auth, RSA signing, and response verification | `B2cApiClient` templates include auth, signing, and verification |
| Miss required fields, enums, or error codes | Parameters and response fields come from local specs |
| Mix multiple hosts under one base URL | Rules require one client per host |
| Get stuck on ERP / third-party app authorization | Includes authorization URL, code exchange, and refresh token rules |

## Key Capabilities

- **Offline search** over bundled `references/specs/*.json`.
- **Chinese-friendly queries** such as 付款, 收款人, 提现, 余额, 入账, 批量付款, 账单支付.
- **API system routing** for User API, Platform API, and LLG Payments v2.
- **Three auth modes**: user Basic, ERP / third-party app Bearer, and platform Basic.
- **ERP authorization assistance**: authorization URL, callback code handling, access token exchange, and refresh token code skeletons.
- **Java / Python code generation** for clients, business methods, request / response models, and optional Webhook verification.
- **Incremental integration** using `@env`, `@auth`, and `@apis` markers.
- **Cross-platform usage** on Windows, macOS, and Linux.

## How It Works

1. **Describe your need**  
   Example: “Integrate entry transaction query and batch payment result query in Java.”

2. **Pick API system and auth mode**  
   The skill identifies User API, Platform API, or LLG Payments v2.

   For User API, use ERP mode when the customer has multiple LianLian accounts, may add more accounts in the future, or is doing ERP integration. Otherwise, use user mode.

3. **Search the exact endpoint**  
   `scripts/search_docs.py` returns paths, sandbox / production URLs, parameters, and response schemas.

4. **Generate code**  
   Code is generated from `assets/` templates. Credentials, private keys, and tokens are injected through environment variables or configuration.

5. **Verify locally and optionally test against sandbox**  
   Syntax / compile checks come first. Sandbox integration tests run only when explicitly requested and valid sandbox credentials are provided.

## API Coverage

| System | Audience | Content |
|--------|----------|---------|
| **User API** (v1) | Single merchant or ERP acting for merchants | Collection, entry, withdrawal, balance, fund flow, FX rate, KYC, currency wallet, supplier payout, virtual card, trade material |
| **Platform API** (v1) | Platforms / service providers | Bulk payment, bill payment, account binding |
| **LLG Payments** (v2) | Marketplace disbursement | Merchant registration, user registration, payment to merchant, client balance |

All requests use `LLPAY-Signature` with SHA256WithRSA and RSA 2048. Write operations should use `Idempotency-Key` or the API-specific idempotency field.

## Installation

```bash
npx github:LLGlobal/b2c-openapi-integration
npx github:LLGlobal/b2c-openapi-integration claude
npx github:LLGlobal/b2c-openapi-integration kiro
npx github:LLGlobal/b2c-openapi-integration cursor
npx github:LLGlobal/b2c-openapi-integration codex
npx github:LLGlobal/b2c-openapi-integration copilot
```

Manual installation is also supported by copying `b2c-openapi-integration/` into the target tool’s skills directory.

## Usage

```bash
python scripts/search_docs.py search "入账 查询" 5
python scripts/search_docs.py search "supplier payout" 5
python scripts/search_docs.py list "LLG Payments v2"
python scripts/search_docs.py detail "用户资金提现"
```

## When to Use This vs Online Docs

| Scenario | Recommended |
|----------|-------------|
| Offline / restricted network, or generating integration code | This Skill |
| Latest live contract, newest field changes, real-time sandbox operation | Official online documentation |

The bundled specs are a point-in-time snapshot. Always confirm production integrations against the official online documentation and LianLian support.

## Requirements

- **Search**: Python 3.6+, standard library only.
- **Generated Java client**: default zero-dependency HTTP via `HttpURLConnection`; RSA via the JDK.
- **Generated Python client**: HTTP via `urllib`; RSA signing / verification via `cryptography`.

## Support

- Technical support: dev_support@lianlianpay.com

© 2026 LianLian
