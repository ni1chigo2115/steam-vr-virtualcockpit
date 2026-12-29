# steam-vr-virtualcockpit (VRChat SACC system like fork)

**This is the initial version for early adopters (guinea pigs).**
If no issues are found, this version will be designated as Ver 1.0.

If you found this page on your own (not through the author's introduction), please do not spread it widely.

- Only aims at extending the joystick mode. Wheel and other modes are not maintained.
- Experimental. Things break and change without notice.
- Much of the code was written with LLM (AI) assistance. No guarantees. Use at your own risk.

Fork of [steam-vr-wheel](https://github.com/mdovgialo/steam-vr-wheel) 2.5.4a.
VR controllers as a flight stick and throttle (vJoy output), with a SACC-style HUD as a SteamVR overlay.
Python is bundled in `runtime/`.

## How to launch

Install SteamVR and vJoy.  
- Windows 10 1903 or later: https://github.com/jshafer817/vJoy/releases/tag/v2.1.9.1  
- All other users: https://sourceforge.net/projects/vjoystick/files/Beta%202.x/2.1.8.38-190417/  

With vJoy 2.2.2.0, the input of 0.9.2 does not reach the game.

Launch SteamVR.  
Run `VirtualCockpit.bat` included in this ZIP file.  

## vJoy configuration

Set POV to 2.  
Enable 64 or more buttons (supports up to 128).  
Enable all other toggles.  

## Binding `Python.exe` in SteamVR

In the binding settings, select "Code." For the left thumb-rest (on Oculus-style controllers), bind both the left-stick touch and the application menu touch (roughly equivalent to the 'Y' button).  
(This is required for the D-pad functionality.)  
If your controller lacks a button equivalent to a thumb-rest, please substitute it with another available input.  

Several profile settings are provided to get the system running. If these do not meet your needs, please configure them yourself.  
(There should be more than enough configuration options available.)  

## Controls

Basic controls follow the SACC standard used in VRChat:

Grab and tilt the right controller to control roll, pitch, and yaw.  
Grab the left controller and move it forward or backward to adjust throttle power.  
Use the left and right sticks to select specific panels. The actions required to operate a panel depend on your selection settings and the configuration of each individual panel. (The "AC8" profile can serve as an example.)  

## Actions that do not directly affect game output

- Cruise: Saves the current throttle power. Even if you adjust the throttle, the system will immediately return to the throttle power set during "Cruise" mode. Selecting "Double Tilt" activates "Center Mode," which locks the throttle at 50%. (Performing a "Double Tilt" while already in Center Mode will also set the throttle to 50%.)  
This is useful for achieving precise control in games like *Ace Combat*, where the throttle range starting from 50% is particularly sensitive.  

- Engine: Disables the HUD, basic controls, and panel-based inputs. This is useful for temporarily hiding panels—for instance, during cutscenes.  
Certain specific items, the D-pad, and buttons on the left/right controllers remain functional.  
Upon restarting, the throttle power will reset to 0.  

- VIEW: Calculates the HUD position and head orientation, outputting RX and RY values to replicate in-game camera movement. For "flat" (non-VR) games, it is recommended to synchronize your monitor with your HMD to minimize visual discomfort.  

- Subfolders: Allows for the creation of subfolders within the game panel. This is helpful for organizing controls that exceed the 8-item limit; however, be careful to avoid accidental inputs caused by shifting between folders.  

- Config: Immediately enters "Config Mode." In this mode, the current throttle power is maintained, and all other inputs are ignored. Please exercise caution and perform configuration only when it is safe to do so. Within the overlay, all settings are adjusted using the control sticks.  

## HUD "Infinite Distance" (Infinity) setting

When playing "flat" (non-VR) games, select "FakeFar" and adjust the distance of the window as it appears in VR. If you are using vJoy for VR games, select "Far."  
(This eliminates HUD swaying when you move your head.)  

## PC configuration application

This application allows you to manage all settings. Select the profile you wish to configure, then edit and save your changes.  
Adjustments made via the in-HUD menu are also treated as configuration changes; if you do not save them, these changes will be lost.  
Legacy settings from "SteamVRWheel" are no longer functional, so it is best to leave them untouched.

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

**人柱向けの最初のバージョンです。**
問題がなければ、このバージョンを Ver1.0 とします。

本人の紹介ではなく自分でたどり着いた方は、あまり広めないでください。

- ジョイスティック (操縦桿・スロットル) の拡張だけが目的です。ハンドル (wheel) などの機能は手入れしていません。
- 実験段階です。壊れることがあり、仕様も予告なく変わります。
- コードの多くは LLM (AI) との作業で書いたものです。中身の保証はありません。使うときは自己責任でお願いします。

[steam-vr-wheel](https://github.com/mdovgialo/steam-vr-wheel) 2.5.4a の改造版です。
VR コントローラーで操縦桿とスロットルを動かして vJoy に出力し、SACC 風の HUD を SteamVR のオーバーレイで表示します。
Python は `runtime/` に入っています。

## 起動の仕方

SteamVR、vJoyをインストール。  
- Windows 10 1903 以降: https://github.com/jshafer817/vJoy/releases/tag/v2.1.9.1  
- それ以外: https://sourceforge.net/projects/vjoystick/files/Beta%202.x/2.1.8.38-190417/  

vJoy 2.2.2.0 では、0.9.2 の操作がゲームに届きません。

SteamVRを起動。  
このZIP内の VirtualCockpit.bat を実行。  

## vJoy の設定

pov 2  
64以上のボタン（128まで対応）  
残り全てのトグルをオン  

## SteamVR 上での Python.exe のバインド設定

バインド設定で”コード”を選択、左サムレストタッチ（Oculus系統の場合）に左スティックのタッチ＋アプリケーションメニューのタッチ（多分Y相当）をバインド。  
（十字キーを機能させるのに必要です）  
もしあなたのコントローラーにサムレストに相当するボタンがなければ、他の物で代用するなりしてください。  

ゲームを機能させるのに必要なプロファイル設定はいくつか用意しています。満足できない場合は、自力で設定してください。  
（十分すぎるほどの設定項目があるはずです）  

## 操作

基本操作は VRChat の SACC に準じます。

右コントローラーをグラブして傾けるとロールピッチ、ヨー。  
左コントローラーをグラブして前後でスロットルパワーの調整。  
左右スティックでそれぞれのパネルを選択します。パネル実行に必要なアクションは選択設定と、各パネルの設定に準じます。（AC8がサンプルになるはずです。）  

## ゲームの出力を直接しないアクション

- クルーズ：現在のスロットルパワーを保存し、スロットル操作してもすぐさまクルーズで指定されたスロットルパワーに戻ります。  
ダブルティルトで選択するとセンターモードとなり、50％で固定されます。（センターモードからダブルティルトしても50％クルーズになります。）  
エースコンバットのような50％からの出力の幅が極端なゲームである程度の精密操作ができ、便利です。  

- エンジン HUDと基本的な操作、そしてパネルによる操作の出力をオフにします。カットシーンなどで邪魔なパネルを一時的にオフにできます。  
一部項目と十字キー、左右コントローラーのボタンの操作は受け付けています。  
再起動すると、スロットルパワーは0からのスタートになります。  

- VIEW HUDの位置と頭の向きを算出してRX、RYを出力します。ゲームにおける視界移動を再現します。フラットゲームの場合、できればモニターはHMDと同期させた方が違和感がすくなくなります。  

- サブフォルダ  
ゲームパネル上にサブフォルダを設定します、8項目に収まりきらない操作を設定するのに便利ですが、偏移による操作ミスに注意してください。  

- コンフィグ  
即座にコンフィグモードに入ります、コンフィグモード中はスロットルパワーを維持し、すべての操作を受け付けません。操作ミスに気を付け、安全な場面で設定を行ってください。オーバーレイ上ではすべてスティックで設定を行います。  

## HUD の無限遠設定

Flatゲームをプレイする場合はFakeFarを選択して、VR上ウィンドウとの距離を調整してください。VRゲームでvJoyを使用する場合はFarを選択してください。  
（頭を移動させたときのHUDの揺れがなくなります）  

## PC 上の設定アプリ

すべての設定を行えます。設定したいプロファイルを選択し、編集、保存してください。  
HUD上での設定も設定項目の変更として扱われます、保存しないと設定の変更は失われます。  
旧来のSteamVRWheelの設定項目は意味をなさないので、触らない方が賢明です。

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

## 設定の置き場所

設定の置き場所は 2 つだけです。
- `users/vc_user.json`: 全体の設定 (言語、配色、窓の大きさ、スロットルの基準位置、`debug.enabled`)
- プロファイル: `users/Panel/` (プロファイル本体) と `users/Config/` (VR のコンフィグメニューで変えた値)

`debug.enabled` (既定は切、設定タブのスイッチ) を入にすると、調査用の道具が出ます。

## ライセンス

元の steam-vr-wheel (mdovgialo) と同じ MIT です。[LICENSE](LICENSE) を見てください。
フォントなどの表記は [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) にあります。

</details>
