# OemDrv.exe Analysis Summary

## 1. What network URLs or endpoints does OemDrv.exe contact?

*   `http://120.79.152.79/update/`
*   `http://cacerts.digicert.com/DigiCertAssuredIDRootCA.crt0E`
*   `http://cacerts.digicert.com/DigiCertTrustedG4TimeStampingRSA4096SHA2562025CA1.crt0_`
*   `http://cacerts.digicert.com/DigiCertTrustedRootG4.crt0C`
*   `http://crl3.digicert.com/DigiCertAssuredIDRootCA.crl0`
*   `http://crl3.digicert.com/DigiCertTrustedG4TimeStampingRSA4096SHA2562025CA1.crl0`
*   `http://crl3.digicert.com/DigiCertTrustedRootG4.crl0`
*   `http://crl.comodoca.com/AAACertificateServices.crl04`
*   `http://crl.comodoca.com/AAACertificateServices.crl06`
*   `http://crl.comodo.net/AAACertificateServices.crl0`
*   `http://crl.sectigo.com/SectigoPublicCodeSigningCAEVR36.crl0`
*   `http://crl.sectigo.com/SectigoPublicCodeSigningRootR46.crl0`
*   `http://crt.sectigo.com/SectigoPublicCodeSigningCAEVR36.crt0`
*   `http://crt.sectigo.com/SectigoPublicCodeSigningRootR46.p7c0`
*   `http://ocsp.comodoca.com0`
*   `http://ocsp.digicert.com0`
*   `http://ocsp.digicert.com0A`
*   `http://ocsp.digicert.com0C`
*   `http://ocsp.sectigo.com0`
*   `http://ocsp.sectigo.com00`
*   `http://%s/feedback.php`
*   `http://%s/logon.php`
*   `http://%s/modifypsd.php`
*   `http://%s/queryprofile.php?username=%s`
*   `http://%s/queryprofile.php?username=%s&delete=%s`
*   `http://%s/queryprofile.php?username=%s&download=%s`
*   `http://%s/queryprofile.php?username=%s&profile=%s`
*   `http://%s/register.php`
*   `http://%s/%s`
*   `https://sectigo.com/CPS0`
*   `http://%s/submitmacro.php`
*   `http://%s/submitprofile.php`
*   `querysharemacro.php?start=%d&range=%d`
*   `querysharemacro.php?uuid=%s`

## 2. What HID API functions does it import?

*   `HidD_FreePreparsedData`
*   `HidD_GetAttributes`
*   `HidD_GetFeature`
*   `HidD_GetHidGuid`
*   `HidD_GetPreparsedData`
*   `HidD_SetFeature`
*   `HidP_GetCaps`
*   `HidP_GetSpecificButtonCaps`
*   `HidP_GetSpecificValueCaps`

## 3. Which effect names (fixon, breath, audiobe, flower, happy, stream, etc.) appear?

*   `paoma_unit.txt`
*   `stream_unit.txt`
*   `fixon_unit.txt`
*   `breath_unit.txt`
*   `rain_unit.txt`
*   `wheel_unit.txt`
*   `shadow_unit.txt`
*   `perfect_unit.txt`
*   `windmill_unit.txt`
*   `flower_unit.txt`
*   `rotate_unit.txt`
*   `stream_h.txt`
*   `flower.txt`
*   `happy.txt`
*   `audiobar.txt`
*   `ReactionEffect`
*   `RespireType`
*   `WheelMode`

## 4. Is there any mention of firmware, bootloader, or update protocol?

*   `FwVerNeedToUpdate`
*   `ForceUpdate`
*   `SubFw`
*   `Fw file size wrong=%d`
*   `UpdateThread Start, UpdateType=%d, UpdatByUserClick=%d....`
*   `Start check FW, nLocalFwVer=%x, szUID=%s`
*   `no device need update`
*   `device %d need update, inx=%d`
*   `Download FW Err=0x%x`
*   `cfgUPD.Dev[%d]: nFwVer=0x%x, UID=%s, szUrl=%s`
*   `Update by user click: pHidDev->m_nVer=%x, pDev->nFwVerNeedToUpdate=%x`
*   `CSettingKBDlg: pHidDev->m_nVer=%x, pDev->nFwVerNeedToUpdate=%x, bForceUpdate=%x, bWired=%d`
*   `CSettingMSDlg: pHidDev->m_nVer=%x, pDev->nFwVerNeedToUpdate=%x, bWired=%d`

## 5. What VID/PIDs appear?

*   `Dev[%02d]: id=%04x_%04x, UP%xU%xF%dI%dO%dR%d`
*   `lstDEV[%d]: id=%04x_%04x, wireless id=%04x_%04x, fw=%d`
*   `find wired: vid=%04x, pid=%04x, name=%s, dev=%s`
*   `found our wireless: nTy=%x, nID=%x, nVal=%x, id=%04x_%04x`
*   `OnNewDongle: Find new wireless, vid_pid=%04x_%04x, bBT=%x, nPsd=%02x,%02x,%02x,%02x,%02x,%02x`
*   `VID_Wireless`
*   `PID_Wireless`
*   `VID_`
*   `PID_`
*   `Device IN: vid=%04x, pid=%04x, name=%s`
*   `Wrong default dpi value %d for sensor %04x`
*   `Unassigned VID or PID for ini: %s`
*   `VID=0x258a`
*   `PID=0x010C`
*   `VID_Wireless=0x3554`
*   `PID_Wireless=0xfa09`

## 6. What is the entropy verdict on mak.skn?

*   `mak.skn                        size=520        entropy=7.633  HIGH (compressed/encrypted)`

## 7. What registry keys does it use?

*   `Software\\Microsoft\\Windows\\CurrentVersion\\Policies\\Explorer`
*   `Software\\Microsoft\\Windows\\CurrentVersion\\Policies\\Network`
*   `Software\\Microsoft\\Windows\\CurrentVersion\\Policies\\Comdlg32`
*   `KSoftware\\Classes\`
*   `Software\`
*   `SOFTWARE\`
*   `%2\\CLSID`
*   `%2\\Insertable`
*   `%2\\protocol\\StdFileEditing\\verb\\0`
*   `%2\\protocol\\StdFileEditing\\server`
*   `CLSID\\%1`
*   `CLSID\\%1\\ProgID`
*   `CLSID\\%1\\InprocHandler32`
*   `CLSID\\%1\\LocalServer32`
*   `CLSID\\%1\\Verb\\0`
*   `CLSID\\%1\\Verb\\1`
*   `CLSID\\%1\\Insertable`
*   `CLSID\\%1\\AuxUserType\\2`
*   `CLSID\\%1\\AuxUserType\\3`
*   `CLSID\\%1\\DefaultIcon`
*   `CLSID\\%1\\MiscStatus`
*   `CLSID\\%1\\InProcServer32`
*   `CLSID\\%1\\DocObject`
*   `%2\\DocObject`
*   `CLSID\\%1\\Printable`
*   `CLSID\\%1\\DefaultExtension`
*   `Control Panel\\Desktop`
*   `RegOpenKeyExW`
*   `RegOpenKeyW`
*   `RegQueryValueExW`
*   `RegQueryValueW`
*   `RegSetValueExW`
*   `RegDeleteValueW`
*   `RegDeleteKeyW`
*   `RegEnumKeyW`
*   `RegEnumKeyExW`
*   `RegCreateKeyExW`
