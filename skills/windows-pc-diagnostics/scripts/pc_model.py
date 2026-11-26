"""Turn PC_Check.ps1 reports into plain Japanese, without contacting services.

This module interprets reported observations; it does not diagnose faults.
Only sections explicitly marked 取得済み are used. Missing values are never
coerced to zero or False. Thresholds are explanatory app thresholds:
CPU 50/85%, memory 70/85%, free storage <10% OR <10 GiB,
battery charge <=20% while discharging, battery capacity retention <80%.
"""

from math import isfinite


def _dict(value):
    return value if isinstance(value, dict) else {}


def _rows(value):
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return [row for row in value if isinstance(row, dict)]
    return []


def _number(value, minimum=None, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not isfinite(number):
        return None
    if minimum is not None and number < minimum:
        return None
    if maximum is not None and number > maximum:
        return None
    return number


def _percent(value):
    return _number(value, 0, 100)


def _text(value, fallback="未取得"):
    if value is None or isinstance(value, (dict, list)):
        return fallback
    value = str(value).strip()
    return value[:400] if value else fallback


def _fmt(value, suffix="", digits=1):
    if value is None:
        return "未取得"
    number = f"{value:,.{digits}f}".rstrip("0").rstrip(".") if digits else f"{value:,.0f}"
    return number + suffix


def _display_number(value, suffix="", minimum=0):
    return _fmt(_number(value, minimum), suffix)


def _yes_no(value):
    return "有効" if value is True else "無効" if value is False else "未確認"


def _primary(key, title, short, status, tone, percent, detail, action):
    return dict(id=key, title=title, short=short, status=status, tone=tone,
                percent=percent, detail=detail, action=action)


def _detail(key, title, status, tone, explanation, values=None, action=""):
    return dict(id=key, title=title, status=status, tone=tone,
                explanation=explanation, values=values or [], action=action)


def _action(key, title, body, button="", setting_uri=""):
    return dict(id=key, title=title, body=body, button=button, setting_uri=setting_uri)


def build_model(report):
    """Return summary, primary, actions, details and unknowns for the app UI.

    Tones: good (a reported observation is reassuring), info (context),
    watch (check/action), priority (back up first), unknown (not enough data).
    Actions are already ordered; the first one is the recommended next step.
    """
    report = _dict(report)
    sections = _dict(report.get("Sections"))

    def data(key):
        section = _dict(sections.get(key))
        if section.get("Status") != "取得済み" or not isinstance(section.get("Data"), dict):
            return None
        return section["Data"]

    unknowns, actions, details, primary = [], [], [], []

    def unknown(label):
        if label not in unknowns:
            unknowns.append(label)

    system = data("System")
    performance = data("Performance")
    volumes = data("Volumes")
    disks = data("Disks")
    battery = data("Battery")
    security = data("Security")
    events = data("Events")
    python = data("Python")
    gpu = data("Gpu")

    # The three home cards use everyday descriptions. The bar always means
    # usage, not a health score. Missing measurements get no bar.
    cpu = _percent(_dict(performance).get("CpuPercent"))
    if cpu is None:
        unknown("処理の忙しさ")
        card = _primary("Cpu", "処理の忙しさ", "測定できませんでした", "未確認", "unknown", None,
                        "いま処理にどのくらい余裕があるか、確認できませんでした。", "もう一度調べると確認できる場合があります。")
    elif cpu >= 85:
        card = _primary("Cpu", "処理の忙しさ", _fmt(cpu, "% 使用"), "かなり忙しい状態", "watch", cpu,
                        "処理が集中しています。操作への反応が遅くなる場合があります。", "作業や更新が落ち着いてから、もう一度調べてください。")
        actions.append(_action("cpu", "処理の負荷が落ち着くか確認", "作業や更新が終わっても重い場合は、使用量の多いアプリを確認してください。", "アプリの使用量を見る"))
    elif cpu >= 50:
        card = _primary("Cpu", "処理の忙しさ", _fmt(cpu, "% 使用"), "処理を使っています", "info", cpu,
                        "ある程度の処理が動いています。作業中にはこの程度になることがあります。", "操作が重くなければ、この項目ですぐにすることはありません。")
    else:
        card = _primary("Cpu", "処理の忙しさ", _fmt(cpu, "% 使用"), "いまは余裕あり", "good", cpu,
                        "測定したときは、処理に余裕がありました。", "操作が重くなったときに調べ直すと、そのときの違いがわかります。")
    primary.append(card)
    cpu_values = [("処理の使用率", _fmt(cpu, "%")), ("測定の範囲", "短時間の測定値。PCの性能点数ではありません。")]
    for row in _rows(_dict(system).get("Cpus")):
        cpu_values.append(("CPU", _text(row.get("Name"))))
    details.append(_detail("Cpu", card["title"], card["status"], card["tone"], card["detail"], cpu_values, card["action"]))

    memory = _percent(_dict(system).get("MemoryUsedPercent"))
    memory_free = _number(_dict(system).get("FreeMemoryGiB"), 0)
    if memory is None:
        unknown("作業用メモリの使用量")
        card = _primary("Memory", "アプリを開く余裕", "測定できませんでした", "未確認", "unknown", None,
                        "同時にアプリを使う余裕を確認できませんでした。", "もう一度調べると確認できる場合があります。")
    elif memory >= 85:
        card = _primary("Memory", "アプリを開く余裕", _fmt(memory, "% 使用"), "空きが少なめ", "watch", memory,
                        "作業用メモリをかなり使っています。アプリの切り替えが重くなる場合があります。", "使っていないアプリやブラウザのタブを閉じてから、もう一度調べてください。")
        actions.append(_action("memory", "使っていないアプリ・タブを閉じる", "必要な作業を保存してから閉じてください。その後に調べ直すと、空きが増えたか確認できます。", "アプリの使用量を見る"))
    elif memory >= 70:
        card = _primary("Memory", "アプリを開く余裕", _fmt(memory, "% 使用"), "使用量がやや多め", "info", memory,
                        "まだ空きはあります。アプリやタブを増やすと、動作が重くなる場合があります。", "重さを感じたら、使っていないアプリやタブを閉じてください。")
    else:
        card = _primary("Memory", "アプリを開く余裕", _fmt(memory, "% 使用"), "いまは余裕あり", "good", memory,
                        "測定したときは、作業用メモリに余裕がありました。", "この項目ですぐにすることはありません。")
    primary.append(card)
    details.append(_detail("Memory", "作業用メモリ", card["status"], card["tone"], card["detail"], [
        ("使用率", _fmt(memory, "%")), ("空き", _fmt(memory_free, " GiB")),
        ("Windowsが使える合計", _display_number(_dict(system).get("UsableMemoryGiB"), " GiB")),
        ("メモリとは", "アプリが作業中に使う場所です。ファイルの保存容量とは別です。")], card["action"]))

    drive_rows = _rows(_dict(volumes).get("Items"))
    drive_info = []
    for row in drive_rows:
        free = _number(row.get("FreeGiB"), 0)
        free_pct = _percent(row.get("FreePercent"))
        low = (free is not None and free < 10) or (free_pct is not None and free_pct < 10)
        drive_info.append((row, free, free_pct, low))
    low_drives = [entry for entry in drive_info if entry[3]]
    complete = [entry for entry in drive_info if entry[1] is not None and entry[2] is not None]
    incomplete = len(complete) < len(drive_info)
    selected = None
    if low_drives:
        selected = min(low_drives, key=lambda x: (x[2] if x[2] is not None else 101, x[1] if x[1] is not None else float("inf")))
    elif complete:
        selected = min(complete, key=lambda x: x[2])
    if selected is None:
        unknown("ファイルの保存容量")
        card = _primary("Space", "ファイルを保存する余裕", "測定できませんでした", "未確認", "unknown", None,
                        "あとどのくらい保存できるか、確認できませんでした。", "エクスプローラーの「PC」で空き容量を確認できます。")
    else:
        row, free, free_pct, is_low = selected
        drive = _text(row.get("Drive"), "保存先")
        short = f"{drive} 空き 約{_fmt(free, 'ギガ', 0)}" if free is not None else f"{drive} 空き {_fmt(free_pct, '%')}"
        if low_drives:
            card = _primary("Space", "ファイルを保存する余裕", short, "空きが少なめ", "watch", None if free_pct is None else 100-free_pct,
                            "空きが少なく、ファイル保存やアプリの更新に影響する場合があります。", "大切なファイルを確認してから、不要なファイルを整理してください。")
            names = "・".join(_text(x[0].get("Drive"), "保存先") for x in low_drives)
            actions.append(_action("space", f"{names} の空きを増やす", "必要なデータを確認してから整理してください。保存装置の注意がある場合は、先にバックアップします。", "保存容量の設定を開く", "ms-settings:storagesense"))
        elif incomplete:
            card = _primary("Space", "ファイルを保存する余裕", short, "取得した分には余裕あり", "info", 100-free_pct,
                            "確認できた保存先には空きがあります。一部の保存先は確認できませんでした。", "ほかの保存先はエクスプローラーの「PC」で確認できます。")
        else:
            card = _primary("Space", "ファイルを保存する余裕", short, "空きに余裕あり", "good", 100-free_pct,
                            "ファイルを保存する場所には、いまのところ余裕があります。", "この項目で急いで整理する必要はありません。")
    if incomplete:
        unknown("一部の保存先の空き容量")
    primary.append(card)
    space_values = []
    for row, free, free_pct, _ in drive_info:
        name = _text(row.get("Drive"), "保存先")
        space_values.append((name, f"空き {_fmt(free, ' GiB')} / 全体 {_display_number(row.get('SizeGiB'), ' GiB')} / 空き {_fmt(free_pct, '%')}"))
    space_values.append(("表示する保存先", "複数ある場合は、空きの少ない保存先を優先します。"))
    details.append(_detail("Space", "ファイルの保存容量", card["status"], card["tone"], card["detail"], space_values, card["action"]))

    disk_rows = _rows(_dict(disks).get("Items"))
    bad_disks = [row for row in disk_rows if str(row.get("Health", "")).lower() in ("warning", "unhealthy")]
    disk_values = [("保存装置", " / ".join((_text(row.get("Model")), _text(row.get("Type")), _text(row.get("Health")), _text(row.get("OperationalStatus"))))) for row in disk_rows]
    if bad_disks:
        details.append(_detail("Disk", "SSD・HDDの報告", "先にバックアップ", "priority",
                               "保存装置から注意または異常が報告されています。原因や故障の確定には、追加の診断が必要です。", disk_values,
                               "大切なデータを別の保存先にコピーし、メーカーの診断で確認してください。"))
        actions.append(_action("backup", "大切なファイルを先にバックアップ", "保存装置から注意が報告されています。整理や診断の前に、必要なファイルを別の保存先へコピーしてください。", "保存装置の報告を見る"))
    elif not disk_rows or any(str(row.get("Health", "")).lower() != "healthy" for row in disk_rows):
        unknown("SSD・HDDの報告状態")
        details.append(_detail("Disk", "SSD・HDDの報告", "判断できません", "unknown", "保存装置の報告が不足しているため、状態を判断できません。", disk_values,
                               "不調がある場合は、メーカーの診断で確認してください。"))
    else:
        details.append(_detail("Disk", "SSD・HDDの報告", "異常の報告なし", "good", "Windowsが取得した範囲では、保存装置から異常は報告されていません。寿命を測る検査ではありません。", disk_values,
                               "大切なデータは定期的にバックアップしてください。"))

    detected = _dict(battery).get("Detected")
    if detected is False:
        details.append(_detail("BatteryCharge", "電池の残量", "電池の情報なし", "info", "Windowsがバッテリーを列挙しませんでした。デスクトップPCでは対象外です。"))
        details.append(_detail("BatteryHealth", "電池の劣化具合", "電池の情報なし", "info", "バッテリー非搭載か、Windowsから情報を取得できない状態です。"))
    elif detected is not True:
        unknown("電池の残量")
        unknown("電池の劣化具合")
        details.append(_detail("BatteryCharge", "電池の残量", "未確認", "unknown", "電池の有無や充電残量を確認できませんでした。"))
        details.append(_detail("BatteryHealth", "電池の劣化具合", "未確認", "unknown", "充電できる最大量の情報を確認できませんでした。充電残量から劣化は判断しません。"))
    else:
        charges = _rows(battery.get("Charge"))
        valid_charges = [(row, _percent(row.get("ChargePercent"))) for row in charges]
        valid_charges = [(row, p) for row, p in valid_charges if p is not None]
        low_charge = [(row, p) for row, p in valid_charges if p <= 20 and row.get("Status") == "放電中"]
        charge_values = [(_text(row.get("Battery"), "バッテリー"), f"{_fmt(_percent(row.get('ChargePercent')), '%')} / {_text(row.get('Status'))}") for row in charges]
        if low_charge:
            details.append(_detail("BatteryCharge", "電池の残量", "充電してください", "watch", "残量が少なく、電池を使って動いています。残量が少ないだけで劣化とは判断しません。", charge_values,
                                   "充電器を接続してください。"))
            actions.append(_action("charge", "充電器を接続する", "残量が20%以下で、電池を使って動いています。作業中に電源が切れないよう充電してください。"))
        elif valid_charges:
            details.append(_detail("BatteryCharge", "電池の残量", "残量を確認できました", "info", "いま使える電気の残量です。電池そのものの劣化具合とは別です。", charge_values))
        else:
            details.append(_detail("BatteryCharge", "電池の残量", "未確認", "unknown", "充電残量を確認できませんでした。", charge_values))
        if not valid_charges or len(valid_charges) < len(charges):
            unknown("電池の残量（一部または全部）")

        capacities = _rows(battery.get("Capacities"))
        healths = [(row, _number(row.get("HealthPercent"), 0.001, 110)) for row in capacities]
        healths = [(row, p) for row, p in healths if p is not None]
        health_values = [(_text(row.get("Battery"), "バッテリー"), _fmt(_number(row.get("HealthPercent"), 0.001, 110), "%（新品の設計容量との比較）")) for row in capacities]
        health_incomplete = not healths or len(healths) < len(capacities) or len(healths) < len(charges)
        if any(p < 80 for _, p in healths):
            details.append(_detail("BatteryHealth", "電池の劣化具合", "ためられる量が減っています", "watch", "満充電でためられる量が、新品の設計容量の80%未満と報告されています。", health_values,
                                   "実際に使える時間が短くて困る場合は、メーカーに点検・交換を相談してください。"))
        elif health_incomplete:
            details.append(_detail("BatteryHealth", "電池の劣化具合", "一部または全部が未確認", "unknown", "満充電でためられる量の情報が不足しています。充電残量から劣化は判断しません。", health_values,
                                   "使える時間が極端に短いなどの症状があれば、メーカーの診断で確認してください。"))
        else:
            details.append(_detail("BatteryHealth", "電池の劣化具合", "容量を保っています", "good", "満充電でためられる量は、新品の設計容量の80%以上と報告されています。", health_values))
        if health_incomplete:
            unknown("電池の劣化具合（一部または全部）")

    defender = _dict(_dict(security).get("Defender"))
    normal_mode = defender.get("Status") == "取得済み" and defender.get("Mode") == "Normal"
    defender_on = normal_mode and defender.get("AntivirusEnabled") is True and defender.get("RealtimeEnabled") is True
    defender_off = normal_mode and (defender.get("AntivirusEnabled") is False or defender.get("RealtimeEnabled") is False)
    fw_known = _dict(security).get("FirewallStatus") == "取得済み"
    fw_rows = _rows(_dict(security).get("Firewall")) if fw_known else []
    active_fw = [row for row in fw_rows if row.get("Active") is True]
    fw_off = any(row.get("Enabled") is False for row in active_fw)
    active_identification_incomplete = any(row.get("Active") is not True and row.get("Active") is not False for row in fw_rows)
    fw_on = bool(active_fw) and not active_identification_incomplete and all(row.get("Enabled") is True for row in active_fw)
    security_values = [("Defenderの担当モード", _text(defender.get("Mode"))),
                       ("Defenderのウイルス対策", _yes_no(defender.get("AntivirusEnabled")) if normal_mode else "担当・有効性は未確認"),
                       ("Defenderの常時保護", _yes_no(defender.get("RealtimeEnabled")) if normal_mode else "担当・有効性は未確認"),
                       ("定義ファイルの更新日", _text(defender.get("SignatureUpdated")))]
    security_values.extend((f"接続中：{_text(row.get('Profile'), 'ネットワーク')}", _yes_no(row.get("Enabled"))) for row in active_fw)
    products = _dict(security).get("AntivirusProducts")
    if isinstance(products, list) and products:
        security_values.append(("登録されている製品名", "、".join(_text(product) for product in products)))
    if defender_off or fw_off:
        explanation = "接続中のネットワークの保護、またはDefenderの保護に無効な項目があります。"
        details.append(_detail("Security", "ウイルス対策・通信の保護", "保護設定を確認", "watch", explanation, security_values,
                               "Windows セキュリティで、現在の警告と保護を担当する製品を確認してください。"))
        actions.append(_action("security", "保護機能の設定を確認する", "Windows セキュリティで、無効になっている保護と現在の警告を確認してください。", "保護設定を開く", "ms-settings:windowsdefender"))
    elif defender_on and fw_known and fw_on:
        details.append(_detail("Security", "ウイルス対策・通信の保護", "保護が有効です", "good", "Defenderの保護と、接続中のネットワークの通信保護が有効と報告されています。ウイルス感染の有無は検査していません。", security_values))
    else:
        unknown("保護機能の担当・有効性（一部または全部）")
        details.append(_detail("Security", "ウイルス対策・通信の保護", "すべては確認できません", "unknown", "他社のウイルス対策が担当する構成などでは、有効性を確認できません。製品名の登録だけでは判断しません。", security_values,
                               "Windows セキュリティで、現在どの製品が保護しているか確認できます。"))

    groups = _dict(events).get("Groups")
    event_rows = _rows(groups)
    failed = [row for row in event_rows if row.get("Provider") == "Microsoft-Windows-WindowsUpdateClient" and _number(row.get("EventId"), 0) == 20]
    positive_failed = [row for row in failed if _number(row.get("Count"), 0) != 0]
    if events is None or not isinstance(groups, (list, dict)):
        unknown("Windows更新の失敗記録")
        details.append(_detail("Updates", "Windows更新の記録", "記録は未取得", "unknown", "更新失敗の記録を確認できませんでした。現在の更新状態はWindowsの設定で確認できます。"))
    elif positive_failed:
        counts = [_number(row.get("Count"), 0) for row in positive_failed]
        total = sum(count for count in counts if count is not None)
        count_text = _fmt(total, "件", 0) if all(count is not None for count in counts) else "件数は未確認"
        values = [("過去7日の取得範囲", count_text), ("注意", "同じ更新の再試行を含みます。未解決の更新の数ではありません。")]
        values.extend(("直近の失敗記録", _text(row.get("Latest"))) for row in positive_failed)
        details.append(_detail("Updates", "Windows更新の記録", "直近の結果を確認", "watch", "更新に失敗した記録があります。その後に成功したか、いまも失敗しているかは今回の情報ではわかりません。", values,
                               "更新の履歴で、直近の更新が成功しているか確認してください。"))
        actions.append(_action("updates", "Windows更新の履歴を確認する", "過去に失敗した記録があります。解決済みの可能性もあるため、直近の更新が成功しているか確認してください。", "更新の履歴を開く", "ms-settings:windowsupdate-history"))
    else:
        details.append(_detail("Updates", "Windows更新の記録", "取得範囲に失敗記録なし", "info", "取得した過去7日のエラー記録には、更新の失敗が見つかりませんでした。更新が最新という判定ではありません。", [("記録の範囲", "過去7日間・最大500件")],
                               "最新の更新状態は、Windows Updateの画面で確認できます。"))

    python_rows = [row for row in _rows(_dict(python).get("Items"))
                   if _text(row.get("Command"), "").lower().replace("\\", "/").rsplit("/", 1)[-1] != "py.exe"
                   and row.get("Architecture") in ("x64", "x86", "ARM64")]
    python_values = []
    for row in python_rows:
        arch = {"x64": "64bit版", "x86": "32bit版", "ARM64": "ARM64版"}[row["Architecture"]]
        value = f"{_text(row.get('Version'))} / {arch}"
        if ("Python本体の候補", value) not in python_values:
            python_values.append(("Python本体の候補", value))
    if python_rows:
        details.append(_detail("Python", "Pythonアプリの準備", "本体の候補あり", "info", "Python本体の候補が見つかりました。追加パッケージや、個々のアプリの起動成功を確認した結果ではありません。", python_values))
    else:
        unknown("Python本体の候補")
        details.append(_detail("Python", "Pythonアプリの準備", "候補は未確認", "unknown", "Python本体の候補を確認できませんでした。未インストールとは断定できません。", [("起動役と本体", "py.exeは起動役です。表示された形式をPython本体の形式として扱いません。")]))

    gpu_rows = _rows(_dict(gpu).get("Items"))
    if gpu_rows:
        gpu_values = []
        for row in gpu_rows:
            gpu_values.extend([("画像処理を担当する装置", _text(row.get("Name"))), ("ドライバー", _text(row.get("DriverVersion"))), ("画面の解像度", _text(row.get("Resolution")))])
        details.append(_detail("Gpu", "画面・画像処理の装置", "名前を確認できました", "info", "装置名と画面の情報です。ゲームやAIに適しているか、故障があるかの判定はしていません。", gpu_values))
    else:
        unknown("画面・画像処理の装置")
        details.append(_detail("Gpu", "画面・画像処理の装置", "未確認", "unknown", "装置名や画面の情報を確認できませんでした。"))

    system_values = [(label, _text(_dict(system).get(key))) for label, key in [
        ("メーカー", "Manufacturer"), ("機種", "Model"), ("Windows", "Windows"),
        ("Windowsのバージョン", "DisplayVersion"), ("Windowsのビルド", "Build"), ("形式", "Architecture")]]
    system_values.append(("起動してから", _display_number(_dict(system).get("UptimeHours"), " 時間")))
    details.append(_detail("System", "このPCの基本情報", "情報を確認できました" if system else "未確認", "info" if system else "unknown",
                           "機種名やWindowsのバージョンです。性能や故障の判定ではありません。", system_values))
    if system is None:
        unknown("このPCの基本情報")

    # Specific actions override historical records. A memory reading in the
    # seventies is context, not a critical action or evidence of failure.
    priority = {"backup": 1, "charge": 5, "security": 10, "space": 15,
                "cpu": 20, "memory": 21, "updates": 30}
    actions.sort(key=lambda row: priority[row["id"]])
    first = actions[0]["id"] if actions else None
    summary_map = {
        "backup": ("priority", "大切なファイルを先にバックアップしてください", "保存装置から注意が報告されています。必要なデータを別の保存先へコピーしてから、状態を確認しましょう。"),
        "charge": ("watch", "充電器を接続してください", "電池の残量が少なく、充電せずに動いています。作業を続ける前に充電しましょう。"),
        "security": ("watch", "PCの保護設定を確認しましょう", "保護機能に無効な項目が報告されています。Windows セキュリティで現在の警告を確認してください。"),
        "space": ("watch", "ファイルを保存する空きが少なめです", "保存や更新に影響する場合があります。必要なデータを確認してから整理しましょう。"),
        "cpu": ("watch", "いまは処理がかなり忙しい状態です", "操作への反応が遅くなる場合があります。作業や更新が落ち着いてから、もう一度調べてください。"),
        "memory": ("watch", "同時に開くアプリを少し減らしましょう", "作業用メモリの空きが少なめです。使っていないアプリやタブを閉じてから、もう一度調べてください。"),
        "updates": ("watch", "Windows更新の履歴を確認しましょう", "過去に更新が失敗した記録があります。解決済みかどうか、直近の更新結果を確認してください。"),
    }
    # A historical update failure remains an action, but does not obscure
    # what the measurements say about using the PC right now.
    if first and first != "updates":
        tone, headline, body = summary_map[first]
    elif all(card["tone"] == "unknown" for card in primary):
        tone, headline, body = "unknown", "いまの状態を確認できませんでした", "処理・作業の余裕・保存容量を判断する情報が不足しています。もう一度調べると、取得できる場合があります。"
    elif memory is not None and memory >= 70:
        tone, headline, body = "info", "同時に作業する余裕が少なくなっています", "測定時は、作業用メモリをやや多めに使っていました。使っていないアプリやタブを閉じると、作業の余裕を増やせます。"
    elif cpu is not None and cpu >= 50:
        tone, headline, body = "info", "いまは処理を使っています", "作業中には使用量が増えることがあります。操作が重くなければ、急いで対処する必要はありません。"
    elif any(card["tone"] == "unknown" for card in primary):
        tone, headline, body = "unknown", "一部の状態を確認できませんでした", "情報を取得できた項目と、確認できなかった項目があります。下の3項目で、わかった範囲を確認できます。"
    elif first == "updates":
        tone, headline, body = "info", "いまの処理と保存場所には余裕があります", "測定時は、処理と作業用メモリに余裕がありました。Windows更新は、履歴で直近の結果を確認しましょう。"
    else:
        tone, headline, body = "good", "いまの処理と保存容量には余裕があります", "取得できた範囲では、すぐに対処が必要な項目は見つかりませんでした。確認できなかった項目は、詳しい情報に表示しています。"
    source_time = _text(report.get("FinishedAt") or report.get("StartedAt"), "測定時刻は不明")
    return {
        "summary": dict(tone=tone, headline=headline, body=body, source_time=source_time),
        "primary": primary,
        "actions": actions,
        "details": details,
        "unknowns": unknowns,
    }
