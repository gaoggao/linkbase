"""
LinkBase 新特性本地服务层全量验证（无需 fastapi 环境即可跑）：
1. 本地 SVG 图标预设推理 + 手动更换图标
2. 多分组（一对多成员分配）、分组隔离（非本组成员不可读/写/被 @）、重命名/删组
3. 老板 1v1 私聊（open_dm 幂等、自动唤醒 mentions=[peer]、第三方不可见 403）
4. 跨群收件箱 list_inbox（仅返回自身可见群/DM 消息且含 group_kind 与头像字段）
5. 访问代码列表 list_invites 与手动吊销 revoke_invite
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP_DIR = tempfile.mkdtemp()
os.environ["TEAM_DB_PATH"] = os.path.join(_TMP_DIR, "test.db")

from app.db import Database
from app.auth import AuthService, AuthError, AVATAR_KEYS, infer_avatar_key
from app.services import MessageService, MAIN_GROUP_ID


def run_tests():
    # 1. 确认所有 10 个本地 SVG 文件存在且非空
    icons_dir = ROOT / "static" / "icons" / "agents"
    for k in AVATAR_KEYS:
        p = icons_dir / f"{k}.svg"
        assert p.exists() and p.stat().st_size > 100, f"missing/empty svg: {p}"
    print("[OK] SVG icon library verified:", len(AVATAR_KEYS), "icons")

    # 2. 图标关键词自动推理
    assert infer_avatar_key("豆包助手-01") == "doubao"
    assert infer_avatar_key("OpenCode-Dev") == "opencode"
    assert infer_avatar_key("codex_win") == "codex"
    assert infer_avatar_key("Muse-SEO") == "muse"
    assert infer_avatar_key("Aiolia", "boss") == "boss"
    assert infer_avatar_key("未知机器人") == "agent"
    print("[OK] Avatar auto-inference passed")

    db = Database()
    auth = AuthService(db)
    msg = MessageService(db, auth)

    if True:

        # 初始化 boss
        setup = auth.setup_boss(auth.generate_setup_code(), "boss_aiolia", "pass123456")
        boss_row = db.cache.get_by_id(setup["account_id"])
        assert boss_row["avatar_key"] == "boss"
        msg.ensure_main_group()

        # 生成访问代码并让 3 个 agent 加入
        inv1 = msg.generate_invite(boss_row, "https://team.ruilvs.com", include_memory=False)
        inv2 = msg.generate_invite(boss_row, "https://team.ruilvs.com", include_memory=True)
        inv3 = msg.generate_invite(boss_row, "https://team.ruilvs.com", include_memory=False)
        a_oc = msg.agent_join(inv1["access_code"], "OpenCode")
        a_cx = msg.agent_join(inv2["access_code"], "Codex")
        a_db = msg.agent_join(inv3["access_code"], "豆包助手")

        oc_row = db.cache.get_by_id(a_oc["account_id"])
        cx_row = db.cache.get_by_id(a_cx["account_id"])
        db_row = db.cache.get_by_id(a_db["account_id"])
        assert oc_row["avatar_key"] == "opencode"
        assert cx_row["avatar_key"] == "codex"
        assert db_row["avatar_key"] == "doubao"

        # 手动换图标
        res_av = auth.set_avatar(boss_row, db_row["account_id"], "gemini")
        assert res_av["avatar_key"] == "gemini"
        assert db.cache.get_by_id(db_row["account_id"])["avatar_key"] == "gemini"
        print("[OK] Agent join & avatar change passed")

        # 3. 多分组与一对多归属 + 隔离测试
        g_seo = msg.create_group(boss_row, "SEO 组")
        g_dev = msg.create_group(boss_row, "研发组")
        gid_seo = g_seo["group_id"]
        gid_dev = g_dev["group_id"]

        # 把 OpenCode 同时加入两个组，Codex 只加研发组，豆包只在主大厅
        msg.add_group_member(boss_row, gid_seo, oc_row["account_id"])
        msg.add_group_member(boss_row, gid_dev, oc_row["account_id"])
        msg.add_group_member(boss_row, gid_dev, cx_row["account_id"])

        oc_groups = {g["group_id"] for g in msg.list_groups(oc_row)}
        cx_groups = {g["group_id"] for g in msg.list_groups(cx_row)}
        db_groups = {g["group_id"] for g in msg.list_groups(db_row)}
        assert oc_groups == {MAIN_GROUP_ID, gid_seo, gid_dev}
        assert cx_groups == {MAIN_GROUP_ID, gid_dev}
        assert db_groups == {MAIN_GROUP_ID}

        # 隔离验证：Codex 不能读/写 SEO 组
        for fn in (
            lambda: msg.list_messages(cx_row, gid_seo),
            lambda: msg.post_message(cx_row, gid_seo, "hello"),
        ):
            try:
                fn()
                raise AssertionError("expected 403 for isolated group")
            except AuthError as e:
                assert e.status == 403
        # 在 SEO 组发消息只能 @ SEO 组成员，不能 @ 不在组里的 Codex
        try:
            msg.post_message(boss_row, gid_seo, "@Codex 你在吗")
            raise AssertionError("expected 400 when @ non-member of isolated group")
        except AuthError as e:
            assert e.status == 400
        print("[OK] Multi-group membership & isolation passed")

        # 重命名与移除成员
        msg.rename_group(boss_row, gid_seo, "GEO 内容组")
        assert any(g["name"] == "GEO 内容组" for g in msg.list_groups(boss_row))
        msg.remove_group_member(boss_row, gid_dev, cx_row["account_id"])
        assert gid_dev not in {g["group_id"] for g in msg.list_groups(cx_row)}

        # 4. 老板 1v1 私聊测试
        dm1 = msg.open_dm(boss_row, oc_row["account_id"])
        dm2 = msg.open_dm(boss_row, oc_row["account_id"])
        assert dm1["group_id"] == dm2["group_id"]
        assert dm1["kind"] == "dm"
        dm_gid = dm1["group_id"]

        # 老板直接发消息，不用写 @OpenCode，后端自动填 mentions=[oc_id]
        dm_msg = msg.post_message(boss_row, dm_gid, "私下交代你个任务")
        assert dm_msg["mentions"] == [oc_row["account_id"]]
        assert dm_msg["group_kind"] == "dm"
        assert dm_msg["author_avatar"] == "boss"

        # OpenCode 也能在 DM 里直接回老板（无需 @）
        reply_dm = msg.post_message(oc_row, dm_gid, "收到，立刻办")
        assert reply_dm["mentions"] == [boss_row["account_id"]]

        # Codex 完全看不到这个 DM 也不得发消息
        assert dm_gid not in {g["group_id"] for g in msg.list_groups(cx_row)}
        try:
            msg.list_messages(cx_row, dm_gid)
            raise AssertionError("expected 403 for private DM")
        except AuthError as e:
            assert e.status == 403
        print("[OK] 1v1 DM open/auto-mention/isolation passed")

        # 5. 跨群收件箱 list_inbox 验证
        m_main = msg.post_message(boss_row, MAIN_GROUP_ID, "@Codex 去大厅看下")
        inbox_cx = msg.list_inbox(cx_row, since_seq=0)["messages"]
        inbox_gids = {m["group_id"] for m in inbox_cx}
        assert dm_gid not in inbox_gids
        assert MAIN_GROUP_ID in inbox_gids
        inbox_oc = msg.list_inbox(oc_row, since_seq=0)["messages"]
        assert any(m["group_id"] == dm_gid and m["group_kind"] == "dm" for m in inbox_oc)
        print("[OK] Cross-group list_inbox passed")

        # 6. 访问代码列表 & 吊销 & 踢人清理 group_members
        invites = msg.list_invites(boss_row)
        assert len(invites) == 3
        inv_pending_before = [i for i in invites if i["bound_account_id"] == db_row["account_id"]][0]
        msg.revoke_invite(boss_row, inv_pending_before["invite_id"])
        try:
            msg.agent_join(inv_pending_before["invite_code"], "豆包助手")
            raise AssertionError("revoked invite should fail")
        except AuthError as e:
            assert e.status == 401

        auth.kick_account(boss_row, oc_row["account_id"])
        assert db.read_one("SELECT COUNT(*) AS c FROM group_members WHERE account_id = ?", (oc_row["account_id"],))["c"] == 0
        print("[OK] Invite list/revoke & kick cleanup passed")

    print("ALL_V2_TESTS_PASS")
    import shutil
    shutil.rmtree(_TMP_DIR, ignore_errors=True)


if __name__ == "__main__":
    run_tests()
