---
type: internal-rules
description: 联调测试规范（第 7 步加载，默认不执行）——Java + Python，跨平台
---

# 联调测试规范

> 第 7 步"联调测试"时加载。**默认不执行**——仅当用户明确要求"跑/联调/测试"且已提供有效沙箱凭证时才生成并执行。门禁：业务代码编译/语法零错误后才能进入。

## 1. 测试目标

- 为用户**本次接入的每个接口**生成一个测试用例，一个不少
- 默认只跑到"生成 + 编译/语法通过"；执行联调需用户显式确认
- 仅打沙箱地址，绝不打生产

## 2. 架构约束

### Java（JUnit）
| 约束 | 规则 | 原因 |
|------|------|------|
| 唯一入口 | 只有 `runAllTests()` 加 `@Test` | 控制执行顺序 |
| 子用例 | `testXxx()` 为 `private void` 无参 | 共享上下文、避免顺序不可控 |
| 上下文共享 | 用类字段（如 `currentPayeeId`）替代参数传递 | |
| 内部异常 | 每个 `testXxx()` 内 try-catch | 单个失败不影响后续 |
| 破坏性操作排最后 | 注销/删除类放末尾 | 避免破坏测试数据 |

### Python（pytest / unittest）
- 一个 `test_run_all()` 入口按序调用各 `_test_xxx()`；或独立用例但用 fixture 控顺序
- 每个子用例内部 try/except，记录 PASS/FAIL/SKIP
- 破坏性用例最后

## 3. 测试参数约定

- 时间范围：当前 -2 天 ~ 当天
- 分页：`pageNum=1, pageSize=10`（字段名以接口 `detail` 为准）
- 写操作：`Idempotency-Key` / `externalTransId` / `request_id` 用随机 UUID，保证可重复执行
- 金额/币种用接口文档示例值；币种默认 USD（除非接口要求特定币种）

## 4. 依赖前序数据的用例（回退策略）

很多接口依赖先前步骤产生的 ID（如先创建收款人拿到 `payeeId` 再付款）。处理：
1. 前序用例把 ID 写入类字段/共享上下文
2. 后续用例读取；若为空 → 尝试用"查询列表"接口找一个可用对象
3. 找不到 → 该用例 SKIP 并打印原因，不让整体失败

## 5. 凭证与环境

- 凭证从**环境变量**读取，测试代码不硬编码：
  `LLP_DEVELOPER_ID` / `LLP_TOKEN`(或 `LLP_ACCESS_TOKEN`/`LLP_MASTER_TOKEN`) / `LLP_PRIVATE_KEY` / `LLP_PUBLIC_KEY` / `LLP_BASE_URL`(默认沙箱)
- 缺凭证时：用例打印"未配置凭证，SKIP"，不报错

## 6. 不生成测试的接口

| 接口 | 原因 |
|------|------|
| Webhook 接收端 | 方向是连连回调商户，无法主动调沙箱验证；验证=编译/语法通过 |
| 异步回调 / 通知类 | 同上 |

## 7. 跨平台执行命令（先判定 OS）

### Java（Maven）
```bash
# macOS / Linux
export LLP_DEVELOPER_ID=... LLP_TOKEN=... LLP_PRIVATE_KEY=... LLP_PUBLIC_KEY=...
mvn -q -DfailIfNoTests=false -Dtest=B2cApiIntegrationTest#runAllTests test
```
```powershell
# Windows PowerShell（每个 -D 参数用双引号）
$env:LLP_DEVELOPER_ID="..."; $env:LLP_TOKEN="..."; $env:LLP_PRIVATE_KEY="..."; $env:LLP_PUBLIC_KEY="..."
mvn -q "-DfailIfNoTests=false" "-Dtest=B2cApiIntegrationTest#runAllTests" test
```
- 找不到 `mvn`：mac/Linux 用 `which mvn`；Windows 用 `Get-Command mvn` 或 `Get-ChildItem -Recurse -Filter mvn.cmd`
- `Unable to locate the Javac Compiler`：JAVA_HOME 指向了 JRE；mac 用 `export JAVA_HOME=$(/usr/libexec/java_home)`，Windows 设 `$env:JAVA_HOME` 指向 JDK

### Python
```bash
# macOS / Linux
export LLP_DEVELOPER_ID=... ; python3 -m pytest -k b2c -s      # 或：python3 b2c_api_integration.py
```
```powershell
# Windows
$env:LLP_DEVELOPER_ID="..."; python -m pytest -k b2c -s
```
- `python` 找不到时用 `python3`（mac/Linux）

## 8. 测试报告

仅控制台打印，不生成文件。每个用例记录：接口名、URL、耗时、PASS/FAIL/SKIP、失败原因。末尾汇总：总数/通过/失败/跳过/通过率。

## 9. 常见错误速查

| 错误 | 正确做法 |
|------|---------|
| 每个 `testXxx()` 都加 `@Test` 且带参 | 只有 `runAllTests()` 加 `@Test`，子用例无参 private |
| 用例 `throws Exception` 向外抛 | 内部 try-catch，不外抛 |
| 注销/删除排在中间 | 必须最后 |
| 缩减接口数量 | 每个接入接口都要有用例 |
| 验签失败当成网络错误 | 检查 payload 拼接、时间戳 5 分钟、私钥/公钥配对 |
| 假定 Windows 命令 | 先判 OS 给对应命令；`python`→`python3` |
| 硬编码凭证 | 一律读环境变量 |
