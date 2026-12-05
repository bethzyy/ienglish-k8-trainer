# K8 ADB over Wi-Fi: connect + basic facts
$adb = 'C:\D\CAIE_tool\platform-tools\adb.exe'
& $adb kill-server 2>$null | Out-Null
& $adb connect 192.168.31.250:5555
& $adb devices -l
& $adb -s 192.168.31.250:5555 shell "getprop ro.debuggable; getprop ro.secure; getprop ro.adb.secure; getprop persist.sys.usb.config; getprop service.adb.tcp.port; getprop sys.usb.config; getprop ro.build.version.release; getprop ro.product.model; getprop ro.boot.verifiedbootstate; getprop ro.boot.selinux; getprop init.svc.adbd; id; getenforce"
