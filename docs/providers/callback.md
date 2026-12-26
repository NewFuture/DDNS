# Callback Provider 配置指南

Callback Provider 是一个通用的自定义回调接口，允许您将 DDNS 更新请求转发到任何自定义的 HTTP API 端点或者webhook。这个 Provider 非常灵活，支持 GET 和 POST 请求，并提供变量替换功能。

返回 [所有服务商](/providers/) 查看更多选项

## 基本配置

| 参数 | 说明 | 必填 | 示例 |
|------|------|------|------|
| `id` | 完整回调URL地址，支持变量替换 | ✅ | `https://api.example.com/ddns?domain=__DOMAIN__&ip=__IP__` |
| `token` | POST 请求体（JSON对象或JSON对象字符串），省略或空字符串时使用GET请求 | 可选 | `{"api_key": "your_key"}` 或 `"{\"api_key\": \"your_key\"}"` |
| `dns` | 固定值 `"callback"`，表示使用回调方式 | ✅ | `"callback"` |

## 完整配置示例

```jsonc
{
    "$schema": "https://ddns.newfuture.cc/schema/v4.1.json",
    "dns": "callback",
    "id": "https://api.example.com/ddns?domain=__DOMAIN__&ip=__IP__", // 完整回调 URL，不支持 endpoint
    "token": "", // 空字符串表示使用 GET 请求， 有值时使用 POST 请求
    "index4": ["url:http://api.ipify.org", "public"],
    "index6": "public",
    "ipv4": ["ddns.newfuture.cc"],
    "ipv6": ["ddns.newfuture.cc", "ipv6.ddns.newfuture.cc"]
}
```

### 参数说明

| 参数    | 说明         | 类型           | 取值范围/选项                       | 默认值    | 参数类型   |
| :-----: | :----------- | :------------- | :--------------------------------- | :-------- | :--------- |
| index4  | IPv4 来源     | 数组           | [参考配置](../config/json.md#ipv4-ipv6)  | `default` | 公用配置   |
| index6  | IPv6 来源     | 数组           | [参考配置](../config/json.md#ipv4-ipv6)   | `default` | 公用配置   |
| ipv4    | IPv4 域名     | 数组           | 域名列表                           | 无        | 公用配置   |
| ipv6    | IPv6 域名     | 数组           | 域名列表                           | 无        | 公用配置   |
| proxy   | 代理设置      | 数组           | [参考配置](../config/json.md#proxy)        | 无        | 公用网络   |
| ssl     | SSL 验证方式  | 布尔/字符串    | `"auto"`、`true`、`false`            | `auto`    | 公用网络   |
| cache   | 缓存设置      | 布尔/字符串    | `true`、`false`、`filepath`        | `true`    | 公用配置   |
| log     | 日志配置      | 对象           | [参考配置](../config/json.md#log)             | 无        | 公用配置   |

## 请求方式

| 方法 | 条件       | 描述               |
|------|------------|--------------------|
| GET  | token 省略或为空字符串 | 使用 URL 查询参数 |
| POST | token 为 JSON 对象或 JSON 对象字符串 | 使用 JSON 请求体；`{}` 或 `"{}"` 发送 `{}` |

对象 token 仅适用于 callback，会覆盖继承配置和环境变量中的 token；CLI `--token` 仍优先于配置文件。
对象字段不会生成隐式的 `token_<key>` URL 替换变量；自定义替换项请通过显式 `extra` 字段提供。
完整回调 URL 必须放在 `id` 中，不要设置 `endpoint`。为保护请求体内容，调试日志不记录 POST 请求体。

### HTTP 响应与缓存

Callback 仅将最终 HTTP 状态为 200–299 的响应视为成功，允许响应体为空，例如 HTTP 204。
HTTP 404、429 及其他非 2xx 状态均视为失败，不会将本次 IP 写入成功缓存，后续同步仍会重试。
Callback 不解析 HTTP 200 响应体中的自定义业务错误；如需报告更新失败，请让回调接口返回适当的非 2xx HTTP 状态。

### GET 请求示例

```jsonc
{
    "$schema": "https://ddns.newfuture.cc/schema/v4.1.json",
    "dns": "callback",
    "id": "https://api.example.com/update?domain=__DOMAIN__&ip=__IP__&type=__RECORDTYPE__",
    "token": "",
    "index4": ["url:http://api.ipify.org", "public"],
    "ipv4": ["ddns.newfuture.cc"]
}
```

```http
GET https://api.example.com/update?domain=ddns.newfuture.cc&ip=192.168.1.100&type=A
```

### POST 请求示例

```jsonc
{
    "$schema": "https://ddns.newfuture.cc/schema/v4.1.json",
    "dns": "callback",
    "id": "https://api.example.com",
    "token": {
        "api_key": "your_secret_key",
        "domain": "__DOMAIN__",
        "value": "__IP__"
    },
    "index4": ["url:http://api.ipify.org", "public"],
    "ipv4": ["ddns.newfuture.cc"]
}
```

```http
POST https://api.example.com
Content-Type: application/json

{
  "api_key": "your_secret_key",
  "domain": "ddns.newfuture.cc",
  "value": "192.168.1.100"
}
```

## 变量替换

Callback Provider 支持以下内置变量，在 URL 和 JSON 请求体的顶层字符串值中自动替换。嵌套对象和数组保持原样发送：

| 变量 | 说明 | 示例值 |
|------|------|--------|
| `__DOMAIN__` | 完整域名 | `sub.example.com` |
| `__IP__` | IP地址（IPv4或IPv6） | `192.168.1.100` 或 `2001:db8::1` |
| `__RECORDTYPE__` | DNS记录类型 | `A`、`AAAA`、`CNAME` |
| `__TTL__` | 生存时间（秒） | `300`、`600` |
| `__LINE__` | 解析线路 | `default`、`unicom` |
| `__TIMESTAMP__` | 当前时间戳 | `1634567890.123` |

## 使用场景

### 1. 自定义 Webhook

将 DDNS 更新通知发送到自定义 webhook：

```jsonc
{
    "id": "https://hooks.example.com/webhook",
    "token": {
        "event": "ddns_update",
        "domain": "__DOMAIN__",
        "new_ip": "__IP__",
        "record_type": "__RECORDTYPE__",
        "timestamp": "__TIMESTAMP__"
    },
    "dns": "callback",
    "index4": ["default"]
}
```

### 2. 使用字符串格式的 token

JSON 字符串格式与对象格式等价：

```jsonc
{
    "id": "https://api.example.com/ddns",
    "token": "{\"auth\": \"your_key\", \"name\": \"__DOMAIN__\", \"value\": \"__IP__\", \"type\": \"__RECORDTYPE__\"}",
    "dns": "callback"
}
```

## 故障排除

### 调试方法

1. **启用调试**: 在配置中设置 `"debug": true`
2. **查看日志**: 检查DDNS运行日志中的详细信息
3. **测试API**: 使用curl或Postman测试回调API
4. **网络检查**: 确保网络连通性和DNS解析正常

### 测试工具

可以使用在线工具测试回调功能：

```bash
# 使用 curl 测试 GET 请求
curl "https://httpbin.org/get?domain=test.example.com&ip=192.168.1.1"

# 使用 curl 测试 POST 请求
curl -X POST "https://httpbin.org/post" \
  -H "Content-Type: application/json" \
  -d '{"domain": "test.example.com", "ip": "192.168.1.1"}'
```

## 相关链接

- [DDNS 项目首页](/)
- [配置文件格式](../config/json.md)
- [命令行使用](../config/cli.md)
- [开发者指南](../dev/provider.md)
