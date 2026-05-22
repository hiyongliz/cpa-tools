# cpa-tools

一些本地使用的小工具。

## 导入 Codex 认证文件

把 ChatGPT/Codex 导出的认证 JSON 转成 CLIProxyAPI 的 `auths` 格式：

```bash
uv run python import_codex_auth.py token.json
```

默认会写入 `auths/` 目录，文件名类似：

```text
auths/codex-user@example.com-free.json
```

从标准输入读取：

```bash
cat token.json | uv run python import_codex_auth.py
```

指定输出目录：

```bash
uv run python import_codex_auth.py token.json --auth-dir /path/to/auths
```

覆盖已存在的目标文件：

```bash
uv run python import_codex_auth.py token.json --force
```

## 注意事项

`token.json` 和 `auths/` 都包含本地凭据，已经在 `.gitignore` 中忽略，不要提交到仓库。

## 运行测试

```bash
uv run python -m unittest discover -s tests
```
