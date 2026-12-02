# 🎸 AstrBot Spotify 智能控制插件 (astrbot_plugin_spotify)

这是一个为 [AstrBot](https://github.com/Soulter/AstrBot) 打造的 Spotify 智能交互插件。安装后，你可以直接用自然语言让大模型帮你搜索歌曲、控制播放、切换设备、切歌、暂停，甚至将好听的歌一键加入你的 Spotify 收藏夹或把当前队列存成歌单！

> **v1.5.1** 修复封面发送、补齐 `user-top-read` scope、修复 `save_queue` 兼容与搜索 `None` 项崩溃、修复多设备切换、收紧非 QQ 平台与授权指令权限，并补齐单元测试与 CI。完整变更见 [CHANGELOG.md](CHANGELOG.md)。

---

## ✨ 核心功能

* 🔍 **智能搜索**：通过自然语言搜索单曲、歌单、歌手、专辑、播客节目、单集、歌手专辑列表、最常听的歌/歌手。
* 🎵 **控制播放**：播放指定歌曲、排队、播放歌单/专辑、暂停/继续、上一首/下一首、调音量/进度、随机/循环、指定设备（电脑/手机/音箱/电视）。
* ❤️ **收藏增强**：一键收藏/移出「喜欢的音乐」或指定歌单、收藏/取消整张专辑、关注/取消关注歌单、把当前队列存成新歌单。
* 🕘 **状态与最近播放**：查看当前播放状态、可用设备列表与最近播放记录（含播放时间）。
* 🖼️ **封面图片**：让 Bot 发封面时（搜索工具 `cover` 类型）直接把当前曲目/播客封面作为图片发出。
* 🤖 **完全融入 LLM**：无需死记硬背指令，直接说“帮我放一首周杰伦的晴天”“切歌”“在手机上播放”“这首歌帮我收藏一下”即可自动调用。

---

## 🛠️ 第一步：准备工作（获取 Spotify 密钥）

由于 Spotify 的限制，你需要先在开发者后台创建一个免费的应用来获取 API 密钥。**请务必仔细阅读这一步，避免后续授权失败！**

1. 登录 [Spotify Developer Dashboard](https://developer.spotify.com/dashboard)。
2. 点击右上角的 **Create app**。
   * **App name / Description**：随便填。
   * **Redirect URIs（极其重要）**：必须精确填写 `http://127.0.0.1:6198/callback`（不要带空格或多余字符），并点击 **Save** 保存。
3. 进入你刚创建的 App，点击 **Settings**，复制 `Client ID` 和 `Client Secret`。
4. **⚠️ 避坑必看（开发者白名单）**：
   新创建的 App 默认处于“开发模式”。必须在 App 的 **User Management** 页面添加用来点歌的 Spotify 账号邮箱，否则授权时会报错 `server_error`。

---

## 📦 第二步：安装与配置

1. 在 AstrBot 插件市场安装 `astrbot_plugin_spotify`，或将本仓库克隆到 `AstrBot/data/plugins/`。
2. 重启 AstrBot，进入 WebUI 管理面板 -> **插件配置** -> `astrbot_plugin_spotify`。
3. 填入配置信息并保存：
   * `client_id`：填入你的 Client ID
   * `client_secret`：填入你的 Client Secret（面板中已遮罩显示）
   * `redirect_uri`：保持默认的 `http://127.0.0.1:6198/callback`

*(注：系统会自动过滤复制时误带入的 Markdown 括号或多余空格；本地脱离 AstrBot 调试可复制 `config.example.json` 为 `config.json`。)*

---

## 🔑 第三步：首次授权流程（仅管理员）

1. 在聊天窗口发送：`/spotify登录`
2. 点击 Bot 返回的授权链接，登录 Spotify 并点击 **Agree**。
3. 授权后网页会跳转到 `127.0.0.1:6198/callback` 并显示“无法访问此网站”，**这是正常的**。
4. 复制浏览器地址栏中的**完整链接**（包含 `?code=...&state=...`）。
5. 回到聊天窗口发送：`/spotify授权 <完整链接>`
6. 看到“✅ 授权成功”后即可使用！

> 如果是从 v1.5.0 或更早版本升级，重新执行一次 `/spotify登录` 即可补充获取 `user-top-read`（最常听的歌/歌手）与 `playlist-read-collaborative` 权限；旧 token 仍可继续正常点歌。

---

## 🛡️ 权限分级与设备选择

### 账号权限

| 配置 | 说明 |
| --- | --- |
| `enable_account_permission` | 总开关。关闭 = 所有平台所有人可用点歌工具；开启 = QQ 核对名单，非 QQ 平台（WebUI/Telegram/Discord 等）按 AstrBot `is_admin()` 判定一级/二级 |
| `enable_tier1_permission` | 一级权限（管理员）。关闭 = 所有人一级；开启 = 仅管理员一级 |
| `enable_tier2_permission` | 二级权限（普通用户）。关闭 = 除管理员外人人二级；开启 = 仅二级名单二级 |
| `admin_accounts` | 一级名单（QQ 号 / 用户 ID），拥有全部 Spotify 控制权限 |
| `tier2_accounts` | 二级名单（QQ 号 / 用户 ID），仅能搜索单曲、排队点歌、查看当前封面 |

* `/spotify登录` 与 `/spotify授权` **始终仅限管理员**（AstrBot 管理员或 `admin_accounts` 名单内用户）。
* 旧配置键 `owner_accounts` / `user_accounts` / `allowed_accounts` 仍保持兼容读取。

### 设备选择

* 工具支持可选参数 `device`，可传“电脑”“手机”“音箱”“电视”或具体设备名；指定设备时即使当前有其它活跃设备也会正确切换。
* 不指定设备时按：当前活跃设备 → 配置首选 `preferred_device_id` → 上次设备 → 唯一设备；多设备且无活跃设备时**不猜测**，返回设备清单让用户确认。
* `allow_device_fallback` 默认关闭；暂停/音量/进度/模式调整绝不会自动唤醒休眠设备出声。
* 暂停状态下点歌会先恢复播放再入队/切歌；`action="play"` 在空闲或切到另一台设备时会替换播放上下文，只想排队请使用 `action="queue"`。

---

## 🐛 常见问题排查

* **Q: 授权时浏览器地址栏出现 `error=server_error`？**
  A: 请确认你的 Spotify 账号邮箱已添加到开发者后台的 User Management 白名单，然后重新 `/spotify登录`。
* **Q: 提示“缺少 `user-read-recently-played` 或 `user-top-read` 权限”？**
  A: 旧缓存 token 不含新权限，重新执行 `/spotify登录` 与 `/spotify授权` 即可。
* **Q: 提示“找不到活跃设备”？**
  A: 在目标设备上打开 Spotify 客户端（必要时随便播 1 秒唤醒），再让 Bot 控制。

---

## 开发与测试

```bash
python -m unittest discover -s tests -v
python -m ruff check .
python -m ruff format --check .
```

*Developed by maolbsMd | MIT License*
