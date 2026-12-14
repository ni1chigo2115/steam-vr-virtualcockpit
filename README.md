# steam-vr-virtualcockpit (VRChat SACC system like fork)

**Personal experimental fork. Please do not share, promote, or redistribute it.**

- Only aims at extending the joystick mode. Wheel and other modes are not maintained.
- Experimental. Things break and change without notice.
- Much of the code was written with LLM (AI) assistance. No guarantees.
- No support. Issues and questions will not be answered. Use at your own risk.

Fork of [steam-vr-wheel](https://github.com/mdovgialo/steam-vr-wheel) 2.5.4a.
VR controllers as a flight stick and throttle (vJoy output), with a HUD as a SteamVR overlay.

## Run

Needs Windows, SteamVR and [vJoy](https://github.com/njz3/vJoy/) (install and configure a vJoy device first). Python is bundled in `runtime/`; nothing else to install.

```
VirtualCockpit/
  VC.bat                 start the cockpit (HUD + vJoy output)
  VC_console.bat         open only the settings console (VC console)
  VC_debug.bat           start with extra console output (for investigating problems)
  install_from_old.bat   copy your settings from an older folder (drag the old folder onto it)
  runtime/  app/         Python and the program. Replace app/ to update; settings stay out of it
  users/                 your settings and profiles (kept when you replace app/)
  README.md, LICENSE, THIRD_PARTY_NOTICES.md   readme (English + Japanese) and licenses
```

1. Start SteamVR, then double-click `VC.bat`. Press Ctrl+C in the console to stop.
2. The VC console window opens next to it: pick a profile, change settings. Most settings apply at the next start; the console says which ones apply live.
3. Moving from an older folder: run `install_from_old.bat "path\to\old\folder"`. It copies `users/` (not `.tmp`/`.bak` files), keeps your `vc_user.json` and throttle pivot, and writes `移行メモ.txt` listing what went where. The old folder is not touched.

Settings live in two places only: `users/vc_user.json` (global: language, colours, window, throttle pivot, `debug.enabled`) and the profiles (`users/Panel/` = the profile, `users/Config/` = values changed from the in-VR config menu).
`debug.enabled` (default `false`, switch in the console's Settings tab) shows the investigation tools. The font test rows and the clock tenths digit are off by default.

Building the folder from the sources (developers): `python tools/make_dist.py <old steam-vr-wheel folder> <output> [--no-users]`. `--no-users` makes a clean folder for other people.

## Controls

- Right grip: grab the stick
- Left grip: grab the throttle
- Touch left touchpad / app menu: POV (d-pad)
- Wrist calibration for the throttle: in the in-VR config menu, DEBUG > PIVOT (hold the stick tilted for 1.5 s). Console keys (`C`, `H`, `F`, `L` ...) work only with `debug.keys` on

## License

MIT, same as the original steam-vr-wheel (mdovgialo). See [LICENSE](LICENSE).
Fonts and other notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

<details>
<summary>ja</summary>

**個人用の実験フォークです。配布・紹介・転載はしないでください。**

- ジョイスティック (操縦桿・スロットル) の拡張だけが目的です。ハンドル (wheel) などの機能は手入れしていません。
- 実験段階です。壊れます。仕様も予告なく変わります。
- コードの多くは LLM (AI) との作業で書いたものです。中身の保証はありません。
- 質問・要望・Issue には答えません。使うなら自己責任でどうぞ。

## なにか

[steam-vr-wheel](https://github.com/mdovgialo/steam-vr-wheel) 2.5.4a の改造版。
VR コントローラーで操縦桿とスロットルを動かし、vJoy に出します。SACC 風の HUD を SteamVR オーバーレイで出します。

## 動かす

要るもの: Windows / SteamVR / vJoy (先に vJoy のデバイスを作っておく)。Python は `runtime/` に入っているので、ほかに入れる物はありません。

1. SteamVR を起動してから `VC.bat` を開く。止めるときはコンソールで Ctrl+C。
2. VC コンソールの窓が開きます。プロファイルを選んだり設定を変えたりします。多くの設定は次の起動から効きます (その場で効く物はコンソールに書いてあります)。
3. 古いフォルダから引き継ぐとき: `install_from_old.bat` に古いフォルダをドラッグします。`users/` を写し (`.tmp` と `.bak` は写さない)、`vc_user.json` とスロットルの基準位置は本人の物を採り、何をどこへ写したかを `移行メモ.txt` に書きます。古いフォルダは触りません。

設定の置き場所は 2 つだけです。`users/vc_user.json` (全体: 言語・配色・窓・スロットルの基準位置・`debug.enabled`) と、プロファイル (`users/Panel/` = 本体、`users/Config/` = VR のコンフィグメニューで変えた値)。
`debug.enabled` (既定 false、コンソールの設定タブのスイッチ) が入のとき、調査用の道具が出ます。文字のテストの段と時計の 0.1 秒の桁は既定で切です。

ソースから組み立てる (開発者): `python tools/make_dist.py <古い steam-vr-wheel フォルダ> <出力先> [--no-users]`。`--no-users` は他の人に配る用 (users/ が空)。

## さわりかた

- 右グリップでつかむ → 操縦桿
- 左グリップでつかむ → スロットル
- 左のタッチパッド / アプリメニューに触れる → 十字キー (POV)
- スロットルの手首の計測: VR のコンフィグメニューの DEBUG > PIVOT (倒したまま 1.5 秒)。コンソールのキー (`C`・`H`・`F`・`L` など) は `debug.keys` が入のときだけ

## ライセンス

元の steam-vr-wheel (mdovgialo) と同じ MIT。[LICENSE](LICENSE) を見てください。
フォントなどの表記は [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

</details>
