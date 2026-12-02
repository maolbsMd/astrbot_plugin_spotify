"""astrbot_plugin_spotify 单元测试（使用轻量 astrbot 桩，不需要真实 AstrBot）。"""

from __future__ import annotations

import asyncio
import os
import stat
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from spotipy.cache_handler import MemoryCacheHandler

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT))


class _DummyLogger:
    def debug(self, *args, **kwargs) -> None: ...

    def info(self, *args, **kwargs) -> None: ...

    def warning(self, *args, **kwargs) -> None: ...

    def error(self, *args, **kwargs) -> None: ...

    def exception(self, *args, **kwargs) -> None: ...


class _FakeMessageChain:
    """模拟 AstrBot 的 MessageEventResult / MessageChain。"""

    def __init__(self, chain: list) -> None:
        self.chain = chain


def _install_astrbot_stubs():
    pkg = types.ModuleType("astrbot")
    pkg.__path__ = []  # type: ignore[attr-defined]

    api = types.ModuleType("astrbot.api")
    api.logger = _DummyLogger()
    api.llm_tool = lambda name=None: lambda fn: fn

    class _Filter:
        @staticmethod
        def command(*args, **kwargs):
            return lambda fn: fn

    event = types.ModuleType("astrbot.api.event")
    event.filter = _Filter()
    event.AstrMessageEvent = object

    class Star:
        def __init__(self, context=None) -> None:
            self.context = context

    class Context: ...

    class StarTools:
        data_root: Path | None = None

        @staticmethod
        def get_data_dir(name: str | None = None) -> str:
            base = StarTools.data_root or Path(tempfile.gettempdir())
            return str(Path(base) / (name or ""))

    def register(*args, **kwargs):
        return lambda cls: cls

    star = types.ModuleType("astrbot.api.star")
    star.Star = Star
    star.Context = Context
    star.StarTools = StarTools
    star.register = register

    pkg.api = api
    sys.modules["astrbot"] = pkg
    sys.modules["astrbot.api"] = api
    sys.modules["astrbot.api.event"] = event
    sys.modules["astrbot.api.star"] = star
    return StarTools


StarTools = _install_astrbot_stubs()

import main as plugin_module  # noqa: E402

TRACK_URI_1 = "spotify:track:1111111111111111111111"
TRACK_URI_2 = "spotify:track:2222222222222222222222"
EPISODE_URI_1 = "spotify:episode:3333333333333333333333"
PLAYLIST_URI_1 = "spotify:playlist:4444444444444444444444"


class _Event:
    def __init__(
        self,
        sender: str = "10001",
        platform: str = "aiocqhttp",
        admin: bool = False,
    ) -> None:
        self._sender = sender
        self._platform = platform
        self._admin = admin
        self.sent: list[_FakeMessageChain] = []

    def get_sender_id(self) -> str:
        return self._sender

    def get_platform_name(self) -> str:
        return self._platform

    def get_platform_id(self) -> str:
        return self._platform

    def is_admin(self) -> bool:
        return self._admin

    def plain_result(self, text: str) -> str:
        return text

    def image_result(self, url: str) -> _FakeMessageChain:
        return _FakeMessageChain([{"type": "image", "url": url}])

    async def send(self, message) -> None:
        # 模拟真实 AstrBot AstrMessageEvent.send 对 message.chain 的访问
        if not hasattr(message, "chain"):
            raise AttributeError(f"'{type(message).__name__}' object has no attribute 'chain'")
        self.sent.append(message)


class _FakeSpotify:
    def __init__(self, with_current_user_playlist_create: bool = True) -> None:
        self.calls: list[tuple[str, tuple, dict]] = []
        self._playback: dict | None = None
        self._devices: list[dict] = []
        self._queue: dict = {}
        self._search_responses: list[dict] = []
        self._top_tracks_exc: Exception | None = None
        if with_current_user_playlist_create:
            self.current_user_playlist_create = self._current_user_playlist_create

    def current_playback(self, **kwargs):
        self.calls.append(("current_playback", (), kwargs))
        return self._playback

    def devices(self):
        self.calls.append(("devices", (), {}))
        return {"devices": self._devices}

    def transfer_playback(self, **kwargs):
        self.calls.append(("transfer_playback", (), kwargs))
        target_id = kwargs.get("device_id")
        for dev in self._devices:
            dev["is_active"] = dev.get("id") == target_id
            if dev["is_active"]:
                self._playback = {"device": dict(dev), "is_playing": bool(kwargs.get("force_play"))}

    def start_playback(self, **kwargs):
        self.calls.append(("start_playback", (), kwargs))
        uris = kwargs.get("uris")
        if uris:
            dev = next(
                (d for d in self._devices if d.get("id") == kwargs.get("device_id")),
                {"id": kwargs.get("device_id") or "d1", "name": "Phone", "is_active": True},
            )
            self._playback = {
                "device": dict(dev, is_active=True),
                "is_playing": True,
                "item": {"uri": uris[0], "name": "Target", "artists": [{"name": "Artist"}]},
            }

    def pause_playback(self, **kwargs):
        self.calls.append(("pause_playback", (), kwargs))

    def add_to_queue(self, uri, **kwargs):
        self.calls.append(("add_to_queue", (uri,), kwargs))

    def next_track(self, **kwargs):
        self.calls.append(("next_track", (), kwargs))

    def previous_track(self, **kwargs):
        self.calls.append(("previous_track", (), kwargs))

    def seek_track(self, position_ms, **kwargs):
        self.calls.append(("seek_track", (position_ms,), kwargs))

    def volume(self, volume_percent, **kwargs):
        self.calls.append(("volume", (volume_percent,), kwargs))

    def shuffle(self, state, **kwargs):
        self.calls.append(("shuffle", (state,), kwargs))

    def repeat(self, state, **kwargs):
        self.calls.append(("repeat", (state,), kwargs))

    def search(self, **kwargs):
        self.calls.append(("search", (), kwargs))
        if self._search_responses:
            return self._search_responses.pop(0)
        return {}

    def artist_albums(self, artist_id, **kwargs):
        self.calls.append(("artist_albums", (artist_id,), kwargs))
        return {
            "items": [
                None,
                {
                    "name": "Album A",
                    "release_date": "2024",
                    "uri": "spotify:album:5555555555555555555555",
                },
            ]
        }

    def current_user_top_tracks(self, **kwargs):
        self.calls.append(("current_user_top_tracks", (), kwargs))
        if self._top_tracks_exc:
            raise self._top_tracks_exc
        return {
            "items": [None, {"name": "Top Song", "artists": [{"name": "A"}], "uri": TRACK_URI_1}]
        }

    def queue(self):
        self.calls.append(("queue", (), {}))
        return self._queue

    def _current_user_playlist_create(self, **kwargs):
        self.calls.append(("current_user_playlist_create", (), kwargs))
        return {"id": "pl_new"}

    def current_user(self):
        self.calls.append(("current_user", (), {}))
        return {"id": "user_legacy"}

    def user_playlist_create(self, **kwargs):
        self.calls.append(("user_playlist_create", (), kwargs))
        return {"id": "pl_legacy"}

    def playlist_add_items(self, **kwargs):
        self.calls.append(("playlist_add_items", (), kwargs))


class SpotifyPluginTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        StarTools.data_root = Path(self._tmp.name) / "data"
        self.config = {
            "client_id": "test_client_id",
            "client_secret": "test_client_secret",
            "redirect_uri": "http://127.0.0.1:6198/callback",
            "requests_timeout": 10,
            "enable_account_permission": True,
            "enable_tier1_permission": True,
            "enable_tier2_permission": False,
            "admin_accounts": ["10001"],
            "tier2_accounts": ["20002"],
        }
        self.ctrl = plugin_module.SpotifyController(object(), self.config)
        self.addCleanup(lambda: asyncio.run(self.ctrl.terminate()))

    # ================= 缓存与 OAuth =================

    def test_private_cache_roundtrip_and_corrupt(self):
        cache_path = Path(self._tmp.name) / "cache" / ".cache"
        cache = plugin_module.PrivateCache(cache_path)
        self.assertIsNone(cache.get_cached_token())

        token = {"access_token": "abc", "refresh_token": "def", "expires_at": 9999999999}
        cache.save_token_to_cache(token)
        self.assertEqual(cache.get_cached_token(), token)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(cache_path.stat().st_mode), 0o600)

        cache_path.write_text("{broken json", encoding="utf-8")
        self.assertIsNone(cache.get_cached_token())

    def test_locked_oauth_handles_fallback_cache_without_refresh_lock(self):
        cache = MemoryCacheHandler(token_info={"access_token": "ok", "expires_at": int(1e12)})
        oauth = plugin_module.LockedOAuth(
            client_id="cid",
            client_secret="csec",
            redirect_uri="http://127.0.0.1:6198/callback",
            cache_handler=cache,
            open_browser=False,
        )
        # MemoryCacheHandler 没有 refresh_lock，降级使用 _CACHE_LOCK 而不报 AttributeError
        refreshed = oauth.refresh_access_token("old_rt")
        self.assertEqual(refreshed["access_token"], "ok")

    def test_required_scope_includes_top_read_and_collaborative(self):
        self.assertIsNotNone(self.ctrl.auth_manager)
        scopes = set(str(self.ctrl.auth_manager.scope).split())
        self.assertIn("user-top-read", scopes)
        self.assertIn("user-read-recently-played", scopes)
        self.assertIn("playlist-read-collaborative", scopes)

    def test_oauth_state_validation_and_single_use(self):
        event = _Event(sender="10001")
        state = self.ctrl._new_oauth_state(event)
        good_url = f"http://127.0.0.1:6198/callback?code=AUTH123&state={state}"
        bad_host = f"http://evil.example/callback?code=AUTH123&state={state}"
        bad_state = "http://127.0.0.1:6198/callback?code=AUTH123&state=wrong"

        self.assertIsNone(self.ctrl._consume_oauth_code(event, bad_host))
        self.assertIsNone(self.ctrl._consume_oauth_code(event, bad_state))
        self.assertEqual(self.ctrl._consume_oauth_code(event, good_url), "AUTH123")
        # 消费后不可重放
        self.assertIsNone(self.ctrl._consume_oauth_code(event, good_url))

    # ================= 权限矩阵与授权指令 =================

    def test_permission_matrix_qq_and_non_qq(self):
        self.assertEqual(
            self.ctrl._permission(_Event(sender="10001", platform="aiocqhttp")), "owner"
        )
        self.assertEqual(
            self.ctrl._permission(_Event(sender="99999", platform="aiocqhttp")), "limited"
        )
        # 非 QQ 平台按 AstrBot is_admin() 分级，不再全员 owner
        self.assertEqual(
            self.ctrl._permission(_Event(sender="tg_admin", platform="telegram", admin=True)),
            "owner",
        )
        self.assertEqual(
            self.ctrl._permission(_Event(sender="tg_user", platform="telegram", admin=False)),
            "limited",
        )

        self.ctrl.config["enable_tier2_permission"] = True
        self.assertEqual(
            self.ctrl._permission(_Event(sender="tg_user", platform="telegram", admin=False)),
            "deny",
        )
        self.assertEqual(
            self.ctrl._permission(_Event(sender="20002", platform="aiocqhttp")),
            "limited",
        )

    def test_auth_commands_require_admin_even_when_account_permission_disabled(self):
        self.ctrl.config["enable_account_permission"] = False
        stranger = _Event(sender="tg_stranger", platform="telegram", admin=False)
        admin = _Event(sender="tg_admin", platform="telegram", admin=True)
        qq_owner = _Event(sender="10001", platform="aiocqhttp", admin=False)

        self.assertFalse(self.ctrl._can_authorize(stranger))
        self.assertTrue(self.ctrl._can_authorize(admin))
        self.assertTrue(self.ctrl._can_authorize(qq_owner))

        async def _run_login(ev):
            return [msg async for msg in self.ctrl.spotify_login(ev)]

        rejected = asyncio.run(_run_login(stranger))
        self.assertIn("仅管理员", rejected[0])
        allowed = asyncio.run(_run_login(admin))
        self.assertIn("authorize", allowed[0])

    # ================= 设备切换与播放控制 =================

    def test_ensure_active_device_switches_when_want_differs_from_active(self):
        sp = _FakeSpotify()
        sp._devices = [
            {"id": "pc-1", "name": "MyPC", "type": "Computer", "is_active": True},
            {"id": "phone-1", "name": "MyPhone", "type": "Smartphone", "is_active": False},
        ]
        sp._playback = {"device": dict(sp._devices[0]), "is_playing": True}
        self.ctrl.sp = sp

        ok = asyncio.run(self.ctrl._ensure_active_device(force_play=True, want="手机"))
        self.assertTrue(ok)
        self.assertEqual(self.ctrl.last_active_device_id, "phone-1")
        transfers = [c for c in sp.calls if c[0] == "transfer_playback"]
        self.assertEqual(len(transfers), 1)
        self.assertEqual(transfers[0][2]["device_id"], "phone-1")

    def test_device_cache_not_hit_when_low_monotonic_and_never_checked(self):
        sp = _FakeSpotify()
        sp._devices = [{"id": "pc-1", "name": "MyPC", "type": "Computer", "is_active": True}]
        sp._playback = {"device": dict(sp._devices[0]), "is_playing": True}
        self.ctrl.sp = sp
        self.ctrl.last_active_device_id = "pc-1"
        self.ctrl._device_ok_at = 0.0

        with mock.patch.object(plugin_module.time, "monotonic", return_value=3.0):
            asyncio.run(self.ctrl._ensure_active_device(force_play=False))
        # 必须真正探测过 current_playback，不能因 3.0 - 0.0 < 8 误走缓存
        self.assertTrue(any(c[0] == "current_playback" for c in sp.calls))

    def test_manage_playback_accepts_float_int_and_passes_device_id(self):
        sp = _FakeSpotify()
        sp._devices = [
            {"id": "pc-1", "name": "MyPC", "type": "Computer", "is_active": True},
            {"id": "phone-1", "name": "MyPhone", "type": "Smartphone", "is_active": False},
        ]
        sp._playback = {"device": dict(sp._devices[0]), "is_playing": True}
        self.ctrl.sp = sp

        admin = _Event(sender="10001")
        out = asyncio.run(self.ctrl.manage_playback(admin, "volume", value=50.0, device="手机"))
        self.assertIn("50%", out)
        vol_calls = [c for c in sp.calls if c[0] == "volume"]
        self.assertEqual(vol_calls[0][1], (50,))
        self.assertEqual(vol_calls[0][2]["device_id"], "phone-1")

        bad = asyncio.run(self.ctrl.manage_playback(admin, "volume", value=50.5))
        self.assertIn("参数类型错误", bad)

    def test_quick_order_play_switches_to_inactive_requested_device(self):
        sp = _FakeSpotify()
        sp._devices = [
            {"id": "pc-1", "name": "MyPC", "type": "Computer", "is_active": True},
            {"id": "phone-1", "name": "MyPhone", "type": "Smartphone", "is_active": False},
        ]
        sp._playback = {
            "device": dict(sp._devices[0]),
            "is_playing": True,
            "item": {"uri": TRACK_URI_2, "name": "Other"},
        }
        sp._search_responses = [
            {
                "tracks": {
                    "items": [{"uri": TRACK_URI_1, "name": "晴天", "artists": [{"name": "Jay"}]}]
                }
            }
        ]
        self.ctrl.sp = sp

        out = asyncio.run(
            self.ctrl.quick_order_song(_Event(sender="10001"), "晴天", action="play", device="手机")
        )
        self.assertIn("已开始播放", out)
        play_calls = [c for c in sp.calls if c[0] == "start_playback"]
        self.assertEqual(play_calls[0][2]["device_id"], "phone-1")
        self.assertEqual(play_calls[0][2]["uris"], [TRACK_URI_1])
        self.assertFalse(any(c[0] == "next_track" for c in sp.calls))

    # ================= 搜索与封面 =================

    def test_cover_sends_message_chain_not_raw_list_and_supports_episode(self):
        sp = _FakeSpotify()
        sp._playback = {
            "is_playing": True,
            "item": {
                "name": "播客第 1 期",
                "images": [{"url": "https://img.example/ep.jpg"}],
            },
        }
        self.ctrl.sp = sp
        ev = _Event(sender="99999")  # 二级权限也可以看封面

        out = asyncio.run(self.ctrl.search_spotify_library(ev, search_type="cover"))
        self.assertIn("已发送封面", out)
        self.assertEqual(len(ev.sent), 1)
        self.assertEqual(ev.sent[0].chain[0]["url"], "https://img.example/ep.jpg")

    def test_search_skips_none_items_and_falls_back_globally(self):
        sp = _FakeSpotify()
        # 区域搜索只有 None，回退全球搜索拿到真实歌单
        sp._search_responses = [
            {"playlists": {"items": [None]}},
            {
                "playlists": {
                    "items": [
                        None,
                        {
                            "name": "Study Beats",
                            "owner": {"display_name": "Spotify"},
                            "uri": PLAYLIST_URI_1,
                        },
                    ]
                }
            },
        ]
        self.ctrl.sp = sp

        out = asyncio.run(
            self.ctrl.search_spotify_library(
                _Event(sender="10001"), keyword="study", search_type="playlist", limit=5.0
            )
        )
        self.assertIn("Study Beats", out)
        self.assertEqual(len([c for c in sp.calls if c[0] == "search"]), 2)

    def test_my_top_tracks_403_guides_relogin(self):
        class _Err(Exception):
            http_status = 403

        sp = _FakeSpotify()
        sp._top_tracks_exc = _Err("forbidden")
        self.ctrl.sp = sp

        out = asyncio.run(
            self.ctrl.search_spotify_library(_Event(sender="10001"), search_type="my_top_tracks")
        )
        self.assertIn("user-top-read", out)
        self.assertIn("/spotify登录", out)

    # ================= 收藏与队列存档 =================

    def test_save_queue_filters_local_uris_and_supports_legacy_spotipy(self):
        # 模拟 spotipy 2.24/2.25（没有 current_user_playlist_create）
        sp = _FakeSpotify(with_current_user_playlist_create=False)
        sp._queue = {
            "currently_playing": {"uri": "spotify:local:artist:album:track:123"},
            "queue": [
                {"uri": TRACK_URI_1},
                {"uri": EPISODE_URI_1},
                {"uri": TRACK_URI_1},
                {"uri": "spotify:local:::bad:1"},
            ],
        }
        self.ctrl.sp = sp

        out = asyncio.run(
            self.ctrl.manage_collection(
                _Event(sender="10001"), action="save_queue", playlist_name="我的队列"
            )
        )
        self.assertIn("2 首歌", out)
        self.assertTrue(any(c[0] == "user_playlist_create" for c in sp.calls))
        add_calls = [c for c in sp.calls if c[0] == "playlist_add_items"]
        self.assertEqual(add_calls[0][2]["items"], [TRACK_URI_1, EPISODE_URI_1])

    # ================= Session 重试与回收 =================

    def test_retry_session_only_retries_idempotent_methods_and_terminate_closes(self):
        session = self.ctrl._get_retry_session()
        adapter = session.get_adapter("https://api.spotify.com")
        self.assertEqual(adapter.max_retries.total, 2)
        self.assertEqual(adapter.max_retries.allowed_methods, frozenset({"GET", "HEAD", "OPTIONS"}))

        with mock.patch.object(session, "close", wraps=session.close) as mocked_close:
            asyncio.run(self.ctrl.terminate())
            mocked_close.assert_called_once()
        self.assertIsNone(self.ctrl._session)


if __name__ == "__main__":
    unittest.main()
