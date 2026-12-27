# steam-vr-virtualcockpit (VRChat SACC system like fork)

**Personal experimental fork. Please do not share, promote, or redistribute it.**

- Only aims at extending the joystick mode. Wheel and other modes are not maintained.
- Experimental. Things break and change without notice.
- Much of the code was written with LLM (AI) assistance. No guarantees.
- No support. Issues and questions will not be answered. Use at your own risk.

Fork of [steam-vr-wheel](https://github.com/mdovgialo/steam-vr-wheel) 2.5.4a.
VR controllers as a flight stick and throttle (vJoy output), with a SACC-style HUD as a SteamVR overlay.

## Requirements

Windows, SteamVR and vJoy (install vJoy and set up a device first). Python is bundled in `runtime/`, so there is nothing else to install.

- vJoy: use one of these versions.
  - Windows 10 1903 or later: [vJoy 2.1.9.1](https://github.com/jshafer817/vJoy/releases/tag/v2.1.9.1)
  - Older Windows: [vJoy 2.1.8.38](https://sourceforge.net/projects/vjoystick/files/Beta%202.x/2.1.8.38-190417/)

With vJoy 2.2.2.0, the input of 0.9.2 does not reach the game.

## Folder

```
VirtualCockpit/
  VirtualCockpit.bat               start the cockpit (HUD + vJoy output)
  VirtualCockpit_ConsoleOnly.bat   open only the Settings Console
  VirtualCockpit_ForceDebug.bat    start with extra console output (for investigating problems)
  AC8_HOTAS_VjoySETTING_GUI.bat    vJoy HOTAS setting GUI for AC8 (saves under users/hotas)
  runtime/  app/                   Python and the program. Replace app/ to update
  users/                           your settings and profiles (kept when you replace app/)
  README.md, LICENSE, THIRD_PARTY_NOTICES.md
```

## Start

1. Start SteamVR, then double-click `VirtualCockpit.bat`. To stop, press Ctrl+C in the console window.
2. The VirtualCockpit Settings Console opens next to it. Pick a profile and change settings there. Most settings apply at the next start; the console says which ones apply at once.
3. The default language is English. To use Japanese, choose it under Language in the Settings tab of the Settings Console. It applies the next time you start.

## Controls

- Right grip: grab the stick
- Left grip: grab the throttle
- Touch the left touchpad or the app menu button: POV (d-pad)
- Throttle wrist calibration (only if the throttle feels off): in the in-VR config menu, DEBUG > PIVOT (hold the stick tilted for 1.5 s)

## Settings

Settings are kept in two places only:
- `users/vc_user.json`: global settings (language, colours, window size, throttle pivot, `debug.enabled`)
- the profiles: `users/Panel/` (the profile itself) and `users/Config/` (values changed in the in-VR config menu)

`debug.enabled` (default off, switch in the Settings tab) shows the investigation tools.

## License

MIT, same as the original steam-vr-wheel (mdovgialo). See [LICENSE](LICENSE).
Fonts and other notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

<details>
<summary>日本語</summary>

**個人用の実験フォークです。配布・紹介・転載はしないでください。**

- ジョイスティック (操縦桿・スロットル) の拡張だけが目的です。ハンドル (wheel) などの機能は手入れしていません。
- 実験段階です。壊れることがあり、仕様も予告なく変わります。
- コードの多くは LLM (AI) との作業で書いたものです。中身の保証はありません。
- 質問・要望・Issue には答えません。使うときは自己責任でお願いします。

[steam-vr-wheel](https://github.com/mdovgialo/steam-vr-wheel) 2.5.4a の改造版です。
VR コントローラーで操縦桿とスロットルを動かして vJoy に出力し、SACC 風の HUD を SteamVR のオーバーレイで表示します。

## 必要なもの

Windows、SteamVR、vJoy (先に vJoy を入れてデバイスを作っておく)。Python は `runtime/` に入っているので、ほかに入れるものはありません。

- vJoy は次のどちらかの版を使ってください。
  - Windows 10 1903 以降: [vJoy 2.1.9.1](https://github.com/jshafer817/vJoy/releases/tag/v2.1.9.1)
  - それより前の Windows: [vJoy 2.1.8.38](https://sourceforge.net/projects/vjoystick/files/Beta%202.x/2.1.8.38-190417/)

vJoy 2.2.2.0 では、0.9.2 の操作がゲームに届きません。

## フォルダ

```
VirtualCockpit/
  VirtualCockpit.bat               コクピットを起動 (HUD と vJoy への出力)
  VirtualCockpit_ConsoleOnly.bat   設定コンソールだけを開く
  VirtualCockpit_ForceDebug.bat    調査用の出力を増やして起動 (問題を調べるとき)
  AC8_HOTAS_VjoySETTING_GUI.bat    AC8 用の vJoy HOTAS 設定 GUI (保存先は users/hotas)
  runtime/  app/                   Python とプログラム。更新は app/ を置き換える
  users/                           自分の設定とプロファイル (app/ を置き換えても残る)
  README.md, LICENSE, THIRD_PARTY_NOTICES.md
```

## 起動

1. SteamVR を起動してから `VirtualCockpit.bat` をダブルクリックします。止めるときはコンソールの窓で Ctrl+C を押します。
2. 横に VirtualCockpit 設定コンソールが開きます。ここでプロファイルを選び、設定を変えます。多くの設定は次の起動から効きます。その場で効くものはコンソールに書いてあります。
3. 表示の言語は、既定では英語です。日本語にするには、設定コンソールの Settings タブの Language で選びます。次の起動から切り替わります。

## 操作

- 右グリップでつかむ: 操縦桿
- 左グリップでつかむ: スロットル
- 左のタッチパッドかアプリメニューのボタンに触れる: 十字キー (POV)
- スロットルの手首の計測 (スロットルの動きがずれるときだけ): VR のコンフィグメニューの DEBUG > PIVOT (倒したまま 1.5 秒)

## 設定の置き場所

設定の置き場所は 2 つだけです。
- `users/vc_user.json`: 全体の設定 (言語、配色、窓の大きさ、スロットルの基準位置、`debug.enabled`)
- プロファイル: `users/Panel/` (プロファイル本体) と `users/Config/` (VR のコンフィグメニューで変えた値)

`debug.enabled` (既定は切、設定タブのスイッチ) を入にすると、調査用の道具が出ます。

## ライセンス

元の steam-vr-wheel (mdovgialo) と同じ MIT です。[LICENSE](LICENSE) を見てください。
フォントなどの表記は [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) にあります。

</details>
