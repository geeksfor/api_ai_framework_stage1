# Python AI 接口自动化框架：Day1–Day5 工程拆解说明

## 1. 整体定位

这套第一阶段工程，本质上是在搭一个**最小可运行的接口自动化执行链**。

执行链路如下：

```text
load_settings
  -> init_logger
  -> HttpClient.send()
  -> AssertionEngine.assert_all()
  -> Extractor.extract()
  -> ContextManager.bulk_set()
  -> EvidenceWriter.write_step()
  -> EvidenceWriter.finalize()
```

如果代入 demo，可以理解为：

```text
/login
  -> 断言 code/status
  -> 提取 token
  -> 写入 context

/profile
  -> 把 Authorization: Bearer ${token} 渲染成真实值
  -> 发请求
  -> 断言 user_id / roles / schema
  -> 记录 evidence
  -> 生成 execution_report.json
```

你可以把它理解成后面 30 天框架的“发动机底盘”。

- `HttpClient` 负责稳定发请求
- `AssertionEngine` 负责验证结果
- `Extractor + ContextManager` 负责串联上下游接口
- `EvidenceWriter` 负责留痕
- `ApiExecutor` 负责把这些模块编排起来

所以第一阶段先不碰 AI，因为没有这层执行底座，后面 AI 生成 case 也跑不起来。

---

## 2. Day1：项目初始化与基础设施

Day1 的目标不是“功能多”，而是“工程能长大”。

### 2.1 `requirements.txt`

作用：把第一阶段必须依赖一次性定下来。

依赖划分：

- `pytest`：单测
- `httpx`：HTTP 请求
- `pydantic`：请求/响应模型
- `jsonpath-ng`：提取和断言路径
- `PyYAML`：环境配置
- `allure-pytest`：报告展示
- `loguru`：日志
- `tenacity`：重试
- `deepdiff`、`jinja2`：先预留给后续扩展

为什么这么设计：
因为接口自动化框架最怕后面补依赖时到处改。第一阶段就把“后面大概率要用”的库铺好，后面 Day6+ 继续接不会打断节奏。

### 2.2 `pytest.ini`

作用：统一 pytest 的发现规则。

```ini
[pytest]
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
addopts = -q
```

为什么这么设计：
这是标准化测试入口。以后 CI 跑的还是这一套，不会出现“本地能跑、CI 找不到测试”的问题。

### 2.3 `.env.example`

作用：给运行环境留一层外部配置入口。

```env
APP_ENV=dev
BASE_URL=https://example.test
OUTPUTS_DIR=outputs
LOG_LEVEL=INFO
DEFAULT_TIMEOUT=10.0
RETRY_ATTEMPTS=3
RETRY_WAIT_SECONDS=0.2
```

为什么这么设计：
后面接真实环境时，不可能把环境地址、超时、重试这些硬编码在 Python 里。先把配置口子开出来，后面切 dev/test/staging 才简单。

### 2.4 `config/env/dev.yaml` 和 `config/env/test.yaml`

作用：多环境配置文件。

示例：

```yaml
http:
  timeout: 10.0
  retry_attempts: 3
  retry_wait_seconds: 0.2
  retry_statuses: [500, 502, 503, 504]
```

为什么这么设计：
`.env` 适合放少量动态变量；`yaml` 适合放结构化配置。两者结合，后面做多环境管理最顺手。

### 2.5 `ai_api_framework/core/config/settings.py`

这是 Day1 最重要的基础文件之一。

#### 作用

负责：

- 加载 `.env`
- 读取 `config/env/*.yaml`
- 合并配置
- 输出强类型的 `AppSettings`

#### 核心结构

```python
class LoggingSettings(BaseModel): ...
class HttpSettings(BaseModel): ...
class AppSettings(BaseModel): ...
```

#### 为什么用 Pydantic

因为配置本身也需要校验。

比如：

- timeout 必须是 float
- retry_attempts 必须是 int
- retry_statuses 必须是 list[int]

如果不用模型，后面容易出现字符串和数字混用，等到请求发出去才报错，很难排查。

#### 关键代码：`_deep_merge`

```python
def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
```

作用：把 yaml 配置和环境变量覆盖配置做深度合并。

为什么不是简单 `dict.update()`：
因为配置是嵌套结构，像 `logging.level`、`http.timeout` 这种，简单覆盖会把整个子节点冲掉。

#### 关键代码：`load_settings()`

```python
load_dotenv(env_file, override=False)
```

这里的设计顺序是：

1. 先加载 `.env`
2. 再判断当前环境 `APP_ENV`
3. 再读 `config/env/dev.yaml` 或 `test.yaml`
4. 再让环境变量覆盖 yaml 配置

这是典型的企业项目配置优先级设计。

### 2.6 `ai_api_framework/core/logging/logger.py`

作用：初始化统一日志。

#### 核心点

- 同时输出到控制台和文件
- 日志文件在 `outputs/framework.log`
- 日志级别来自配置
- 格式统一

#### 关键代码

```python
logger.remove()
```

为什么先 remove：
因为 loguru 默认会有一个 handler，不先移除的话可能重复打印。

```python
logger.add(sys.stdout, ...)
logger.add(str(log_file), ...)
```

为什么一份 stdout、一份 file：
因为你开发时看控制台，问题排查时看日志文件。自动化框架一定要兼顾“实时看”和“事后查”。

### 2.7 `README.md`

作用：让工程可交付。

为什么第一阶段就写 README：
因为后面你要把它放简历、面试、演示，别人不是先看代码，而是先看 README。这不是锦上添花，是工程的一部分。

### 2.8 `run_demo.py`

作用：提供最简单启动入口。

```python
from demos.demo_stage1 import main
```

为什么不把 demo 逻辑直接写这里：
因为 `run_demo.py` 应该是薄入口，真正逻辑放 `demos/` 下，后面 demo 变多也不会乱。

---

## 3. Day2：HTTP Client 与请求执行底座

Day2 的核心思想是：先把“请求发得稳、日志留得清、结构统一”做好。

### 3.1 `ai_api_framework/core/client/models.py`

作用：定义请求和响应的数据模型。

#### `HttpRequestData`

```python
class HttpRequestData(BaseModel):
    step_name: str = "unnamed-step"
    method: str
    url: str
    headers: Dict[str, str]
    params: Dict[str, Any]
    json_body: Optional[Any]
    data: Optional[Any]
    files: Optional[Any]
    timeout: Optional[float]
```

为什么单独建模型：
因为请求信息后面不只是给 `HttpClient` 用，还会给：

- `EvidenceWriter`
- `ApiExecutor`
- 未来的 `ApiCase`
- 未来的 `FlowStep`

如果不模型化，后面会到处传 dict，字段名很快失控。

#### `HttpResponseData`

作用：把 `httpx.Response` 转成框架自己的标准响应结构。

为什么要包一层：
因为你不应该让上层模块都直接依赖 `httpx.Response`。以后即使换成 requests，或者增加更多元信息，上层不需要改。

### 3.2 `ai_api_framework/core/client/http_client.py`

这是 Day2 最核心的文件。

#### 作用

负责：

- 发送 HTTP 请求
- 自动带默认 headers
- 自动注入 request_id / trace_id
- 日志记录
- 重试
- 统一解析响应

#### 关键设计 1：构造函数

```python
self.client = httpx.Client(
    base_url=self.base_url,
    transport=transport,
    timeout=self.http_settings.timeout,
    follow_redirects=True,
)
```

为什么好：

- `base_url` 统一管理
- `transport` 可注入 mock transport，方便测试
- `timeout` 统一管理
- `follow_redirects=True` 更贴近真实接口调用

这里最关键的是 `transport` 可注入，这就是为什么本地 demo 和单测不依赖真实网络也能跑通。

#### 关键设计 2：`_normalize_url()`

```python
if url.startswith("http://") or url.startswith("https://"):
    return url
if not url.startswith("/"):
    url = f"/{url}"
return url
```

为什么要有这个函数：
因为调用方可能传：

- `/login`
- `login`
- `https://xxx/login`

框架层要把输入规整，不应该要求调用方每次都写得特别严格。

#### 关键设计 3：`_prepare_headers()`

```python
merged = dict(self.http_settings.default_headers)
if headers:
    merged.update(headers)

merged.setdefault("X-Request-ID", str(uuid.uuid4()))
merged.setdefault("X-Trace-ID", str(uuid.uuid4()))
```

为什么这么设计：
先放默认 headers，再让业务 headers 覆盖，这是常规优先级。

自动注入 `X-Request-ID` 和 `X-Trace-ID` 很关键：

- 后面排查问题能串日志
- 未来可以接网关 trace
- 后面失败分析也能引用

#### 关键设计 4：`_parse_response_body()`

作用：尽可能把响应解析成 JSON，失败再退回 text。

为什么要做这层：
很多接口返回并不严格，有的 content-type 不规范。如果只按 content-type 判断，容易把本来是 JSON 的内容解析丢掉。

#### 关键设计 5：retry 装饰器

```python
return retry(
    reraise=True,
    stop=stop_after_attempt(self.http_settings.retry_attempts),
    wait=wait_fixed(self.http_settings.retry_wait_seconds),
    retry=retry_if_exception_type((httpx.TimeoutException, httpx.TransportError, RetryableStatusError)),
)
```

为什么不是手写 while 循环：
`tenacity` 更稳定，也更清晰。

为什么把 `RetryableStatusError` 也放进去：
因为不仅网络异常需要重试，像 500/502/503 这种服务端瞬时错误也可能需要重试。

```python
if response.status_code in self.http_settings.retry_statuses:
    raise RetryableStatusError(...)
```

这个设计说明不只考虑“连不上”，也考虑“接口偶发失败”。

#### 关键设计 6：日志打印

```python
logger.info("HTTP Request | step={} method={} url={} ...")
logger.info("HTTP Response | step={} status={} elapsed_ms={:.2f} body={}")
```

为什么日志里带 `step_name`：
因为自动化测试里，定位失败不是只看 URL，而是看“这是哪一步失败的”。

#### 关键设计 7：返回 `HttpResponseData`

```python
return HttpResponseData(
    status_code=response.status_code,
    headers=dict(response.headers),
    body=body,
    text=response.text,
    elapsed_ms=elapsed_ms,
    request_id=request_headers.get("X-Request-ID"),
    trace_id=request_headers.get("X-Trace-ID"),
)
```

为什么要把 request_id / trace_id 放进响应对象：
因为 EvidenceWriter 记录时，需要统一拿到这些字段。

---

## 4. Day3：断言引擎 v1

Day3 的目标是把“验证能力”从测试代码里抽出来，变成框架能力。

### `ai_api_framework/core/assertion/assertion_engine.py`

#### 作用

统一处理各种断言：

- 状态码断言
- JSONPath 等值断言
- 非空断言
- 包含断言
- 长度断言
- 类型断言
- schema 基础校验

#### 关键设计 1：`AssertionResult`

```python
@dataclass
class AssertionResult:
    type: str
    success: bool
    message: str
    path: Optional[str] = None
    expected: Any = None
    actual: Any = None
```

为什么不是只返回 True/False：
因为失败分析一定要看上下文。后面报告里需要知道：

- 什么断言失败了
- path 是什么
- expected 是什么
- actual 是什么

#### 关键设计 2：`evaluate()` 和 `assert_all()` 分开

```python
def evaluate(...)
def assert_all(...)
```

这个拆分的意义是：

- `evaluate()`：只计算结果，不抛异常
- `assert_all()`：如果有失败就抛异常

为什么这么设计：
因为未来 FlowEngine 里会有两种模式：

- fail-fast：有断言失败就停
- continue-on-fail：失败也继续，但要记录下来

#### 关键设计 3：动态分发

```python
handler = getattr(self, f"_assert_{kind}", None)
```

为什么不用一大堆 if/elif：
因为断言类型后面肯定会增加。这种写法扩展性更好，新增断言只要加一个 `_assert_xxx` 方法。

#### 关键设计 4：JSONPath 统一入口

```python
def _get_values(self, response, path):
    return extract_jsonpath(response.body, path)
```

为什么所有断言都走 JSONPath：
因为这是接口自动化里最通用的定位方式。以后不管 response 多复杂，只要 JSONPath 定位到值，断言层不用改。

#### 各断言方法说明

- `_assert_status_code`：最基础的响应状态验证
- `_assert_jsonpath_equals`：用于精确验证字段值
- `_assert_jsonpath_not_empty`：用于验证 token、id、时间戳等字段存在且非空
- `_assert_jsonpath_contains`：用于验证 list、string、dict 的包含关系
- `_assert_jsonpath_length`：支持 `eq/ge/le` 这类区间式长度判断
- `_assert_jsonpath_type`：通过字符串类型名映射 Python 类型
- `_assert_schema_required`：实现简化版 schema 校验

#### 关键设计 5：`_validate_schema()`

作用：递归验证嵌套结构。

这意味着类似下面这种结构也能查：

```python
"meta": {
  "required": ["created_at"],
  "properties": {"created_at": "str"}
}
```

这是一个很好的折中：没有引入太重的 schema 库，但保留了递归能力。

---

## 5. Day4：变量提取与上下文管理

Day4 的目标是让接口之间能串起来。没有上下文，框架只能测单接口，无法跑真实业务流。

### 5.1 `ai_api_framework/core/utils/jsonpath_tools.py`

作用：封装 JSONPath 提取工具。

```python
def extract_jsonpath(data, expression) -> List[Any]
def extract_first(data, expression, default=None) -> Any
```

为什么单独抽成工具文件：
因为断言和提取都会用 JSONPath，不抽出来后面代码会重复。

### 5.2 `ai_api_framework/core/extract/extractor.py`

#### 作用

根据规则从响应 body 提取变量。

支持两种写法：

##### 简写

```python
{
  "token": "$.data.token"
}
```

##### 完整写法

```python
{
  "user_id": {
    "path": "$.data.user.id",
    "required": True,
    "default": 0
  }
}
```

#### 为什么这样设计

- 简写适合高频场景，大部分提取就是“取一个 path”
- 完整写法适合复杂场景，比如允许为空、默认值、必须存在

#### 关键代码

```python
if isinstance(spec, str):
    value = extract_first(body, spec)
    if value is None:
        raise ExtractorError(...)
```

为什么默认取不到就报错：
因为提取变量本身通常是业务关键路径。比如 token 没拿到，你继续跑下个接口已经没意义了。

```python
required = spec.get("required", True)
default = spec.get("default")
```

为什么有 `required/default`：
因为真实业务里有些字段不是强依赖。

### 5.3 `ai_api_framework/core/context/context_manager.py`

#### 作用

保存运行时上下文，并支持：

- `get`
- `set`
- `bulk_set`
- `render`
- `snapshot`

#### 为什么 ContextManager 很关键

后面这些都会依赖它：

- token
- user_id
- order_id
- refund_id
- 多角色上下文
- flow 过程变量
- AI 分析上下文

可以说它是后面整个 FlowEngine 的状态仓库。

#### 关键设计 1：支持点路径

```python
context.set("user.id", 101)
context.get("user.id")
```

为什么不是只支持平铺 key：
因为后面变量会越来越多，平铺很快会乱。点路径让上下文可以有层次。

#### 关键设计 2：`bulk_set()`

作用：把提取结果一把写入。

#### 关键设计 3：`snapshot()`

```python
return deepcopy(self._store)
```

为什么要快照：
因为写 evidence/report 时，要记录当时上下文状态。不能直接把原对象塞进去，否则后面上下文继续变化，历史证据就不准确了。

### 5.4 `ai_api_framework/core/context/template_renderer.py`

#### 作用

递归渲染 `${var}` 占位符，支持：

- dict
- list
- tuple
- str

#### 关键设计 1：`render_data()`

```python
if isinstance(data, dict): ...
if isinstance(data, list): ...
if isinstance(data, tuple): ...
if isinstance(data, str): ...
```

为什么要递归：
因为变量可能出现在：

- headers
- params
- json_body
- url
- 嵌套对象里

#### 关键设计 2：`render_string()`

```python
exact_match = _PLACEHOLDER_PATTERN.fullmatch(template)
if exact_match:
    return context.get(exact_match.group(1))
```

为什么单独判断“整个字符串就是一个占位符”：
因为这样可以保留原类型。

例如：

```python
"user_id": "${user.id}"
```

如果直接做字符串替换，会变成字符串；这里会返回整数 `101`。

而当字符串是：

```python
"Bearer ${token}"
```

这时它必须返回拼接后的字符串。

所以这个设计同时兼顾了：

- 保持类型
- 支持模板拼接

---

## 6. Day5：evidence 与基础报告

Day5 的目标是让执行过程可追溯。这一步非常重要，因为后面做 AI 失败分析、总结报告，全靠这层数据。

### 6.1 `ai_api_framework/core/utils/serialization.py`

#### 作用

把各种对象转成可安全写 JSON 的形式。

```python
def make_json_safe(value: Any) -> Any
def safe_json_dumps(data: Any, ensure_ascii: bool = False, indent: int = 2) -> str
```

为什么需要这个文件：
因为请求/响应/断言结果里可能会出现：

- bytes
- set
- tuple
- 复杂对象

如果直接 `json.dumps()`，很容易报错。

### 6.2 `ai_api_framework/core/evidence/evidence_writer.py`

这是 Day5 的核心文件。

#### 作用

负责：

- 按 step 落 evidence JSON
- 聚合成 `execution_report.json`
- 尝试接入 Allure attachment

#### 关键设计 1：初始化时生成 `run_id`

```python
self.run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
self.run_dir = self.evidence_dir / self.run_id
```

为什么按 run_id 分目录：
因为一次执行里通常不止一个 step，而且多次执行不能互相覆盖。

#### 关键设计 2：`write_step()`

每一步会保存：

- request
- response
- assertions
- extracted
- extra_meta

这里的 `extra_meta` 里存了上下文快照。

为什么要把 `context_snapshot` 放进去：
因为后面看失败时，你会非常想知道“这个 step 执行时 token 是什么？user_id 是多少？上下文里有什么值？”。

#### 关键设计 3：step record 先保存到内存 `self.step_records`

为什么不每次都重新扫描文件夹生成报告：
因为执行过程中已经有结构化数据了，直接聚合最简单。

#### 关键设计 4：`finalize()`

```python
"summary": {
    "total_steps": len(self.step_records),
    "failed_steps": sum(
        1 for step in self.step_records if not all(item.get("success") for item in step["assertions"])
    ),
}
```

为什么先做一个基础 summary：
因为后面 Day25 AI 总结报告也要先有原始统计口径。

#### 关键设计 5：Allure 只是附加层

```python
try:
    import allure
    allure.attach(...)
except Exception:
    return
```

为什么这样做：
因为 Allure 不是核心依赖。框架即使没有 Allure，也必须能正常跑、正常产出 JSON 证据。

---

## 7. 把这些模块串起来的核心文件

### `ai_api_framework/core/runner/api_executor.py`

这是第一阶段最关键的“编排器”。

#### 作用

把前面所有模块串起来，形成一个标准 step 执行流程。

#### 执行流程拆解

##### 第一步：先渲染请求

```python
rendered_request = HttpRequestData(
    ...
    url=self.context.render(request_data.url),
    headers=self.context.render(request_data.headers),
    params=self.context.render(request_data.params),
    json_body=self.context.render(request_data.json_body),
    data=self.context.render(request_data.data),
)
```

为什么在执行器层做渲染，而不是 HttpClient 里做：
因为变量渲染属于“业务上下文层”，不是纯 HTTP 层逻辑。

##### 第二步：发请求

```python
response = self.client.send(rendered_request)
```

##### 第三步：断言

```python
if assertions:
    if fail_on_assertion:
        assertion_results = self.assertion_engine.assert_all(response, assertions)
    else:
        assertion_results = self.assertion_engine.evaluate(response, assertions)
```

为什么保留 `fail_on_assertion`：
这是为 Day14 流程控制预留的。以后 flow 可以配置：某步失败就停，或者失败也继续。

##### 第四步：提取变量并写入上下文

```python
if extract_rules:
    extracted = self.extractor.extract(response.body, extract_rules)
    self.context.bulk_set(extracted)
```

这是整个链路“接口串接口”的关键。

##### 第五步：写 evidence

```python
self.evidence_writer.write_step(
    ...
    extra_meta={"context_snapshot": self.context.snapshot()},
)
```

为什么 evidence 放在 executor 里，而不是各模块自己写：
因为只有 executor 才知道这一步完整发生了什么。

---

## 8. Demo 文件是怎么验证整套底座的

### `demos/demo_stage1.py`

#### 作用

用一个最小完整场景演示框架已经可用。

场景是：

- login 获取 token
- profile 带 token 查资料

这个 demo 同时覆盖了：

- POST 请求
- GET 请求
- 断言
- 提取
- 模板渲染
- evidence/report

#### 为什么用 `httpx.MockTransport`

```python
transport=build_mock_transport()
```

因为第一阶段最重要的是验证框架本身，不是验证外部接口。

如果 demo 依赖真实外网，会带来很多噪音：

- 网络不稳定
- 账号过期
- 环境不可用
- 数据不固定

MockTransport 能保证这套底座在本地稳定演示，非常适合当前阶段。

---

## 9. 测试文件的意义

### `tests/conftest.py`

作用：统一 fixture，集中管理：

- mock transport
- http settings
- executor
- outputs_dir

为什么要用 fixture：
因为多个测试都会复用这些依赖。这样测试文件本身就能更聚焦“行为验证”，而不是重复初始化对象。

### `tests/test_http_client.py`

验证：

- GET 是否成功
- retry 是否成功
- request_id / trace_id 是否注入

说明 Day2 的底座是可靠的。

### `tests/test_assertion_engine.py`

验证各种断言能力：

- status_code
- jsonpath_equals
- not_empty
- contains
- length
- type
- schema_required
- failure raise

说明 Day3 的断言引擎能力覆盖面已经够第一阶段使用。

### `tests/test_context_and_extractor.py`

验证：

- context set/get/render
- extractor 是否正确提取 token/user_id

说明 Day4 的链路串接能力没问题。

### `tests/test_api_executor_demo.py`

这是最关键的一组测试。

它验证的是一整条链：

- login
- extract token
- context 保存
- profile 使用 token
- report 生成
- evidence 文件生成

也就是说，它验证的不是单模块，而是整个 Stage1 是否真的闭环。

---

## 10. 为什么这套设计适合作为后续 30 天的底盘

这套工程的最大优点，不是代码多，而是边界清楚。

### 10.1 HTTP 层和业务层分开

- `HttpClient` 只管 HTTP
- `ContextManager` 只管变量
- `ApiExecutor` 负责编排

所以后面接鉴权、签名、FlowEngine 都不会把代码搅乱。

### 10.2 证据是结构化保存，不依赖展示工具

- JSON 落盘在 `outputs/`
- Allure 只是附加展示

所以后面 AI 失败分析、AI 总结报告都能直接复用原始证据。

### 10.3 断言和提取都配置化

你现在虽然还没正式上 YAML case，但接口已经具备了：

- `assertions` 是 `list[dict]`
- `extract_rules` 是 `dict`

这意味着 Day11 的 `ApiCase YAML` 基本可以直接映射进来。

### 10.4 上下文渲染支持嵌套对象和类型保留

这对后面复杂业务流非常关键，否则一旦请求体复杂，变量渲染就会很痛苦。

---

## 11. 现在最应该重点理解的 5 个文件

如果准备继续往下接，建议先吃透这 5 个：

1. `api_executor.py`：主流程控制中心
2. `http_client.py`：所有请求都会经过它
3. `assertion_engine.py`：后面 AI 生成测试点最终还是要落到断言
4. `context_manager.py` + `template_renderer.py`：后面 flow、多角色、鉴权都依赖上下文
5. `evidence_writer.py`：后面失败分析和报告都要吃它产出的数据

---

## 12. 站在“后面要继续开发”的角度，当前设计的几个亮点

### 亮点 1：`evaluate` / `assert_all` 双模式

给 Day14 的失败策略埋好了钩子。

### 亮点 2：`HttpRequestData` / `HttpResponseData` 模型化

给 Day11 的 ApiCase 和 Day12 的 FlowCase 做好了统一输入输出协议。

### 亮点 3：`context.render()` 递归渲染

给后面复杂 JSON 请求体打好了基础。

### 亮点 4：`EvidenceWriter` 的 `step_records + report`

给 Day24 AI 失败分析、Day25 AI 总结报告打好了数据基础。

### 亮点 5：MockTransport 驱动 demo 和测试

让框架开发能先脱离真实外部系统，极大降低调试成本。

---

## 13. 用一句话总结 Day1–Day5 每天到底在干什么

- **Day1**：搭工程骨架，让项目能跑、能配、能记日志
- **Day2**：把请求发送能力做稳
- **Day3**：把验证能力抽成统一断言引擎
- **Day4**：让接口之间能传变量，真正具备业务流基础
- **Day5**：让每次执行可追溯，给后续 AI 分析和报告铺底

---

## 14. 后续接 Day6–Day10 的建议挂载位置

后面接 Day6–Day10 时，基本可以这样挂：

- `swagger_loader.py`、`swagger_parser.py` 放到 `core/swagger/`
- `llm_client.py` 放到 `core/ai/`
- `ApiCase` / `FlowCase` 放到 `core/models/` 或 `core/case/`
- `FlowEngine` 放到 `core/flow/`
- `auth_handler.py` 放到 `core/auth/`

而现在的 `ApiExecutor` 会继续保留，作为最底层 step 执行单元。

也就是说，后面不是推翻重写，而是在它上面一层层叠能力。

---

## 15. 总结

这套 Day1–Day5 工程，真正做成的不是几个零散模块，而是一条已经可以闭环运行的接口自动化底座：

- 能发请求
- 能做断言
- 能提取变量
- 能串上下文
- 能留 evidence
- 能出基础报告

这也是它最适合作为后续 Day6–Day30 持续演进基础的原因。
