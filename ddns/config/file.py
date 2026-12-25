# -*- coding:utf-8 -*-
"""
Configuration file loader for DDNS. supports both JSON and AST parsing.
@author: NewFuture
"""

from ast import literal_eval
from json import loads as json_decode, dumps as json_encode
from sys import stderr, stdout
from ..provider import CallbackProvider, get_provider_class
from ..util.comment import remove_comment
from ..util.http import request
from ..util.fileio import read_file, write_file

DEFAULT_CONFIG_PATHS = ("config.json", "~/.ddns/config.json", "~/.ddns.json", "/etc/ddns/config.json", "/etc/ddns.json")


def _process_multi_providers(config, cli_dns=None):
    # type: (dict, str | None) -> list[dict]
    """Process v4.1 providers format and return list of configs."""
    result = []

    # 提取全局配置（除providers之外的所有配置）
    global_config = _flatten_single_config(config, exclude_keys=["providers"], preserve_keys=["extra", "http", "token"])

    # 检查providers和dns字段不能同时使用
    if global_config.get("dns"):
        stderr.write("Error: 'providers' and 'dns' fields cannot be used simultaneously in config file!\n")
        raise ValueError("providers and dns fields conflict")

    # 为每个provider创建独立配置
    for provider_config in config["providers"]:
        # 验证provider必须有provider字段
        if not provider_config.get("provider"):
            stderr.write("Error: Each provider must have a 'provider' field!\n")
            raise ValueError("provider missing provider field")

        provider = cli_dns or provider_config.get("dns", provider_config["provider"])
        flat_config = global_config.copy()
        if isinstance(flat_config.get("token"), dict):
            flat_config.update(_flatten_single_config({"token": flat_config.pop("token")}, provider=provider))
        flat_config["dns"] = provider_config["provider"]
        flat_config.update(
            _flatten_single_config(
                provider_config, exclude_keys=["provider"], preserve_keys=["extra"], provider=provider
            )
        )
        result.append(flat_config)
    return result


def _flatten_single_config(config, exclude_keys=None, preserve_keys=None, provider=None):
    # type: (dict, list[str] | None, list[str] | None, str | None) -> dict
    """
    Flatten a single config object with optional key exclusion and preservation.

    Args:
        config: Configuration dictionary to flatten
        exclude_keys: Keys to completely exclude from result
        preserve_keys: Keys to keep as nested dicts without flattening
        provider: Effective provider after CLI and environment selection
    """
    exclude_keys = exclude_keys or []
    preserve_keys = preserve_keys or []
    flat_config = {}
    for k, v in config.items():
        if k in exclude_keys:
            continue
        if k == "token" and isinstance(v, dict) and provider and get_provider_class(provider) is CallbackProvider:
            flat_config[k] = json_encode(v)
        elif isinstance(v, dict) and k not in preserve_keys:
            for subk, subv in v.items():
                flat_config["{}_{}".format(k, subk)] = subv
        else:
            flat_config[k] = v
    return flat_config


def load_config(config_path, proxy=None, ssl="auto", raw=False, timeout=None, cli_dns=None, env_dns=None):
    # type: (str, list[str] | None, bool | str, bool, float | None, str | None, str | None) -> dict|list[dict]
    """
    加载配置文件并返回配置字典或配置字典数组。
    支持本地文件和远程HTTP(S) URL。
    对于单个对象返回dict，对于数组返回list[dict]。
    优先尝试JSON解析，失败后尝试AST解析。

    Args:
        config_path (str): 配置文件路径或HTTP(S) URL
        proxy (list[str] | None): 代理列表，仅用于HTTP或HTTPS请求
        ssl (bool | str): SSL验证配置，仅用于HTTPS请求
        raw (bool): 返回解析后的原始结构，不展开多服务商配置
        timeout (float | None): 远程配置单次请求的超时秒数
        cli_dns (str | None): Provider override from the CLI
        env_dns (str | None): Provider fallback from the environment

    Returns:
        dict|list[dict]: 配置字典或配置字典数组

    Raises:
        Exception: 当配置文件加载失败时抛出异常
    """
    try:
        # 检查是否为远程URL
        if "://" in config_path:
            # 使用HTTP请求获取远程配置
            request_options = {"proxies": proxy, "verify": ssl, "retries": 3}
            if timeout is not None:
                request_options["timeout"] = timeout
            response = request("GET", config_path, **request_options)
            if (response.status not in (200, None)) or not response.body:
                stderr.write("Failed to load {}: HTTP {} {}\n".format(config_path, response.status, response.reason))
                stderr.write("Response body: %s\n" % response.body)
                raise Exception("HTTP {}: {}".format(response.status, response.reason))
            content = response.body
        else:
            # 本地文件加载
            content = read_file(config_path)

        # 移除注释后尝试JSON解析
        content_without_comments = remove_comment(content)
        try:
            config = json_decode(content_without_comments)
        except (ValueError, SyntaxError) as json_error:
            # JSON解析失败，尝试AST解析
            try:
                config = literal_eval(content)
                stdout.write("Successfully loaded config file with AST parser: %s\n" % config_path)
            except (ValueError, SyntaxError) as ast_error:
                if config_path.endswith(".json"):
                    stderr.write("JSON parsing failed for %s\n" % (config_path))
                    raise json_error

                stderr.write(
                    "Both JSON and AST parsing failed for %s\nJSON Error: %s\nAST Error: %s\n"
                    % (config_path, json_error, ast_error)
                )
                raise ast_error
    except Exception as e:
        stderr.write("Failed to load config file `%s`: %s\n" % (config_path, e))
        raise

    if raw:
        return config

    # 处理配置格式：v4.1 providers格式或单个对象
    if "providers" in config and isinstance(config["providers"], list):
        return _process_multi_providers(config, cli_dns)
    provider = cli_dns or config.get("dns", env_dns)
    return _flatten_single_config(config, preserve_keys=["extra", "http"], provider=provider)


def save_config(config_path, config):
    # type: (str, dict) -> bool
    """
    保存配置到文件。

    Args:
        config_path (str): 配置文件路径
        config (dict): 配置字典

    Returns:
        bool: 保存成功返回True

    Raises:
        Exception: 保存失败时抛出异常
    """
    # 补全默认配置
    config = {
        "$schema": "https://ddns.newfuture.cc/schema/v4.1.json",
        "dns": config.get("dns", "debug"),
        "id": config.get("id", "YOUR ID or EMAIL for DNS Provider"),
        "token": config.get("token", "YOUR TOKEN or KEY for DNS Provider"),
        "ipv4": config.get("ipv4", ["ddns.newfuture.cc"]),
        "index4": config.get("index4", ["default"]),
        "ipv6": config.get("ipv6", []),
        "index6": config.get("index6", []),
        "ttl": config.get("ttl", 600),
        "line": config.get("line"),
        "proxy": config.get("proxy", []),
        "cache": config.get("cache", True),
        "cache_max_age": config.get("cache_max_age", 259200),
        "ssl": config.get("ssl", "auto"),
        "log": {
            "file": config.get("log_file"),
            "level": config.get("log_level", "INFO"),
            "format": config.get("log_format"),
            "datefmt": config.get("log_datefmt"),
        },
    }
    try:
        content = json_encode(config, indent=2, ensure_ascii=False)
        # Python 2 兼容性：检查是否需要解码
        if hasattr(content, "decode"):
            content = content.decode("utf-8")  # type: ignore
        write_file(config_path, content)
        return True
    except Exception:
        stderr.write("Cannot open config file to write: `%s`!\n" % config_path)
        raise
