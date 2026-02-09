# RSS 订阅器（CLI + Web）

受 Andrej Karpathy 在 Twitter 的启发（提倡通过 RSS 订阅高质量长文获取信息）：
https://x.com/karpathy/status/2018043254986703167?s=20

本项目“就 Vibe coding”做了一个零依赖（仅 Python 标准库）的 RSS 阅读器，支持增量抓取、去重入库、搜索、已读/收藏、OPML 导入，以及一个极简 Web 界面。

## 快速开始

- 运行环境：Python 3.9+（无需安装三方依赖）
- 初始化数据库：`python3 rss.py init`
- 导入推荐订阅（Karpathy 相关来源在 `hn-popular-blogs-2025.opml`）：
  - `python3 rss.py opml-import hn-popular-blogs-2025.opml`
- 添加订阅：`python3 rss.py add https://example.com/feed.xml`
- 手动同步：`python3 rss.py sync --once`（或常驻 `python3 rss.py sync`）
- 列出文章：`python3 rss.py ls --unread --limit 30`
- 阅读文章：
  - 终端：`python3 rss.py show <文章ID> --read`（可加 `--open` 打开浏览器）
  - Web：`python3 web.py` 后访问 `http://127.0.0.1:8000`

## Web 界面（简洁实用）

- 首页/未读、收藏、订阅列表与详情页；支持分页+懒加载
- 文章详情页支持“标记已读/收藏/打开原文”
- 订阅页可直接添加 URL 或上传 OPML（`.opml/.xml`）

## 目录结构

- `rss.py`：CLI 入口
- `web.py`：Web 入口（WSGI）
- `src/rss_reader/`：数据库、解析、抓取、调度、Web 应用
- `assets/`：样式与示例数据（可选）
- `hn-popular-blogs-2025.opml`：推荐信息源（放在仓库根目录后即可导入）

提示：默认数据库为仓库根目录下的 `rss.db`；可通过 `--db` 指定路径。

## 许可协议

本项目使用 MIT License，详见 `LICENSE` 文件。
