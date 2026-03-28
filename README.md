# AI API Automation Framework - Stage 1 (Day1-Day5)

这是根据你 30 天规划中第一阶段（Day1-Day5）落地的一套**可运行**版本，目标是先把接口自动化的底座打牢：

- Day1：项目初始化、配置、多环境、日志
- Day2：HTTP Client 与请求封装
- Day3：断言引擎 v1
- Day4：变量提取与上下文管理
- Day5：evidence 与基础报告

## 1. 目录结构

```text
api_ai_framework_stage1/
├── ai_api_framework/
│   ├── core/
│   │   ├── assertion/
│   │   │   └── assertion_engine.py
│   │   ├── client/
│   │   │   ├── http_client.py
│   │   │   └── models.py
│   │   ├── config/
│   │   │   └── settings.py
│   │   ├── context/
│   │   │   ├── context_manager.py
│   │   │   └── template_renderer.py
│   │   ├── evidence/
│   │   │   └── evidence_writer.py
│   │   ├── extract/
│   │   │   └── extractor.py
│   │   ├── logging/
│   │   │   └── logger.py
│   │   ├── runner/
│   │   │   └── api_executor.py
│   │   └── utils/
│   │       ├── jsonpath_tools.py
│   │       └── serialization.py
│   └── __init__.py
├── config/
│   └── env/
│       ├── dev.yaml
│       └── test.yaml
├── demos/
│   └── demo_stage1.py
├── outputs/
│   ├── evidence/
│   └── reports/
├── tests/
│   ├── conftest.py
│   ├── test_api_executor_demo.py
│   ├── test_assertion_engine.py
│   ├── test_context_and_extractor.py
│   └── test_http_client.py
├── .env.example
├── pytest.ini
├── requirements.txt
└── run_demo.py
```

## 2. 快速开始

### 2.1 创建虚拟环境
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2.2 安装依赖
```bash
pip install -r requirements.txt
```

### 2.3 配置环境变量
```bash
cp .env.example .env
```

### 2.4 跑测试
```bash
pytest
```

### 2.5 跑 demo
```bash
python run_demo.py
```

执行后你会看到：

- `outputs/evidence/<run_id>/`：每个 step 的 evidence
- `outputs/reports/execution_report.json`：聚合报告

### 2.6 生成 Allure 报告
```bash
pytest --alluredir=allure-results
allure serve allure-results
```

## 3. 第一阶段实现了什么

### Day1
- 项目骨架
- `requirements.txt`
- `pytest.ini`
- `.env.example`
- `settings.py` 多环境配置加载
- `logger.py` 日志初始化

### Day2
- `HttpClient`
- 支持 `GET/POST/PUT/DELETE/PATCH`
- 支持 `headers/params/json/data/files/timeout`
- 支持 retry
- 支持请求前后日志
- 支持 request_id / trace_id 注入预留

### Day3
- `AssertionEngine`
- 支持：
  - 状态码断言
  - JSONPath 等值断言
  - 非空断言
  - 包含断言
  - 列表长度断言
  - schema 基础校验
  - 字段类型断言

### Day4
- `Extractor`
- `ContextManager`
- 支持从响应提取变量
- 支持 `${var}` 模板渲染
- 支持 headers / params / json 变量替换
- 支持运行时上下文读写

### Day5
- `EvidenceWriter`
- 保存请求、响应、断言结果、提取变量
- 输出 step evidence JSON
- 输出聚合 execution_report.json
- 兼容 allure attachment

## 4. 推荐你下一步怎么接

你现在可以直接在这个工程上继续接：
- Day6-Day10：Swagger Loader / Parser / AI 语义补全
- Day11-Day15：ApiCase / FlowCase / FlowEngine

也就是说，这个版本已经不是“示意代码”，而是你后面 30 天工程的底盘。

## 5. 设计原则

1. **先稳定执行，再谈 AI**
   - 没有稳定的请求执行、断言、变量传递，AI 生成 case 也无法落地。

2. **先做运行时证据，再做总结报告**
   - 后面做失败分析、AI 总结，都依赖 Day5 留下来的证据。

3. **上下文与模板渲染尽量通用**
   - 后续 FlowEngine、鉴权、AI case 生成，都可以复用这里的 `ContextManager`。

4. **Allure 只是展示层，不是数据源**
   - 原始数据都写到 `outputs/`，这样后续 CI、失败分析、二次加工更灵活。

## 6. 运行效果示例

demo 的链路是：

1. `/login` 返回 token
2. 从响应提取 `token`
3. 保存到 Context
4. 第二个请求 `/profile` 自动渲染 `Authorization: Bearer ${token}`
5. 断言返回用户信息
6. evidence 和 report 自动落盘

## 7. 兼容性说明

- Python 3.10+
- 优先使用 `httpx`
- 本 demo 默认使用 `MockTransport`，不依赖真实外部网络，方便你本地先跑通底座

## 8. 常用命令

```bash
pytest -q
pytest --maxfail=1 -q
python run_demo.py
```
