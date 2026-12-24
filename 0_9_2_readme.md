

This is the initial version for early adopters (guinea pigs).
If no issues are found, this version will be designated as Ver 1.0.

How to launch:
Install SteamVR and vJoy.
Windows 10 1903 or later: Use this version of vJoy: https://github.com/jshafer817/vJoy/releases/tag/v2.1.9.1
All other users: https://sourceforge.net/projects/vjoystick/files/Beta%202.x/2.1.8.38-190417/

Launch SteamVR.
Run `VirtualCockpit.bat` included in this ZIP file.

vJoy Configuration:
Set POV to 2.
Enable 64 or more buttons (supports up to 128).
Enable all other toggles.

Binding `Python.exe` in SteamVR:
In the binding settings, select "Code." For the left thumb-rest (on Oculus-style controllers), bind both the left-stick touch and the application menu touch (roughly equivalent to the 'Y' button).
(This is required for the D-pad functionality.)
If your controller lacks a button equivalent to a thumb-rest, please substitute it with another available input.

Several profile settings are provided to get the system running. If these do not meet your needs, please configure them yourself.
(There should be more than enough configuration options available.)

Basic controls follow the SACC standard used in VRChat:
Grab and tilt the right controller to control roll, pitch, and yaw.
Grab the left controller and move it forward or backward to adjust throttle power.
Use the left and right sticks to select specific panels. The actions required to operate a panel depend on your selection settings and the configuration of each individual panel. (The "AC8" profile can serve as an example.)

Actions that do not directly affect game output:

・Cruise: Saves the current throttle power. Even if you adjust the throttle, the system will immediately return to the throttle power set during "Cruise" mode. Selecting "Double Tilt" activates "Center Mode," which locks the throttle at 50%. (Performing a "Double Tilt" while already in Center Mode will also set the throttle to 50%.)
This is useful for achieving precise control in games like *Ace Combat*, where the throttle range starting from 50% is particularly sensitive.

・Engine: Disables the HUD, basic controls, and panel-based inputs. This is useful for temporarily hiding panels—for instance, during cutscenes.
Certain specific items, the D-pad, and buttons on the left/right controllers remain functional.
Upon restarting, the throttle power will reset to 0.

・VIEW: Calculates the HUD position and head orientation, outputting RX and RY values ​​to replicate in-game camera movement. For "flat" (non-VR) games, it is recommended to synchronize your monitor with your HMD to minimize visual discomfort.

・Subfolders: Allows for the creation of subfolders within the game panel. This is helpful for organizing controls that exceed the 8-item limit; however, be careful to avoid accidental inputs caused by shifting between folders.

・Config: Immediately enters "Config Mode." In this mode, the current throttle power is maintained, and all other inputs are ignored. Please exercise caution and perform configuration only when it is safe to do so. Within the overlay, all settings are adjusted using the control sticks.

---
HUD "Infinite Distance" (Infinity) Setting:
When playing "flat" (non-VR) games, select "FakeFar" and adjust the distance of the window as it appears in VR. If you are using VJoy for VR games, select "Far."
(This eliminates HUD swaying when you move your head.)

---
PC Configuration Application:
This application allows you to manage all settings. Select the profile you wish to configure, then edit and save your changes.
Adjustments made via the in-HUD menu are also treated as configuration changes; if you do not save them, these changes will be lost.
Legacy settings from "SteamVRWheel" are no longer functional, so it is best to leave them untouched.



-------------------------------

人柱向けの最初のバージョンです。
問題がなければ、このバージョンをVer1.0とします。

起動の仕方。
SteamVR、Vjoyをインストール。
Windows 10 1903 or later - uses this VJOY version https://github.com/jshafer817/vJoy/releases/tag/v2.1.9.1

everyone else: https://sourceforge.net/projects/vjoystick/files/Beta%202.x/2.1.8.38-190417/

SteamVRを起動。
このZIP内の　VirtualCockpit.bat　を実行。

Vjoyの設定
pov 2
64以上のボタン（128まで対応）
残り全てのトグルをオン

StaemVR上でのPython.exeのバインド設定
バインド設定で”コード”を選択、左サムレストタッチ（Oculus系統の場合）に左スティックのタッチ＋アプリケーションメニューのタッチ（多分Y相当）をバインド。
（十字キーを機能させるのに必要です）
もしあなたのコントローラーにサムレストに相当するボタンがなければ、他の物で代用するなりしてください。

ゲームを機能させるのに必要なプロファイル設定はいくつか用意しています。満足できない場合は、自力で設定してください。
（十分すぎるほどの設定項目があるはずです）

基本操作はVRChatのSACCに準じます。
右コントローラーをグラブして傾けるとロールピッチ、ヨー。
左コントローラーをグラブして前後でスロットルパワーの調整。
左右スティックでそれぞれのパネルを選択します。パネル実行に必要なアクションは選択設定と、各パネルの設定に準じます。（AC8がサンプルになるはずです。）

ゲームの出力を直接しないアクション。

・クルーズ：現在のスロットルパワーを保存し、スロットル操作してもすぐさまクルーズで指定されたスロットルパワーに戻ります。
ダブルティルトで選択するとセンターモードとなり、50％で固定されます。（センターモードからダブルティルトしても50％クルーズになります。）
エースコンバットのような50％からの出力の幅が極端なゲームである程度の精密操作ができ、便利です。

・エンジン　HUDと基本的な操作、そしてパネルによる操作の出力をオフにします。カットシーンなどで邪魔なパネルを一時的にオフにできます。
一部項目と十字キー、左右コントローラーのボタンの操作は受け付けています。
再起動すると、スロットルパワーは0からのスタートになります。

・VIEW　HUDの位置と頭の向きを算出してRX、RYを出力します。ゲームにおける視界移動を再現します。フラットゲームの場合、できればモニターはHMDと同期させた方が違和感がすくなくなります。

・サブフォルダ
ゲームパネル上にサブフォルダを設定します、8項目に収まりきらない操作を設定するのに便利ですが、偏移による操作ミスに注意してください。

・コンフィグ
即座にコンフィグモードに入ります、コンフィグモード中はスロットルパワーを維持し、すべての操作を受け付けません。操作ミスに気を付け、安全な場面で設定を行ってください。オーバーレイ上ではすべてスティックで設定を行います。



---
HUDの無限遠設定。
Flatゲームをプレイする場合はFakeFarを選択して、VR上ウィンドウとの距離を調整してください。VRゲームでVjoyを使用する場合はFarを選択してください。
（頭を移動させたときのHUDの揺れがなくなります）

---
PC上設定アプリ
すべての設定を行えます。設定したいプロファイルを選択し、編集、保存してください。
HUD上での設定も設定項目の変更として扱われます、保存しないと設定の変更は失われます。
旧来のSteamVRWheelの設定項目は意味をなさないので、触らない方が賢明です。


