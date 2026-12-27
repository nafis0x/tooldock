; Open chats keep their helper, which waits while this file exists. See desktop/connect.
!define UPDATE_MARK "$LOCALAPPDATA\dev.tooldock.desktop\data\updating"

; AI apps keep the engine open, and Windows cannot replace a file that is in use.
; The window goes first, because it starts a new engine when the old one ends.
!macro STOP_ENGINE
  nsExec::Exec 'taskkill /F /IM tooldock.exe'
  Pop $0
  nsExec::Exec 'taskkill /F /T /IM tooldock-engine.exe'
  Pop $0
  Sleep 500
!macroend

; Commands of AI apps stop during an update. Say so before it happens.
; A silent update does not ask. Exit code 1 tells the new installer that the user said no.
!macro WARN_BEFORE_UPDATE
  ${If} $UpdateMode <> 1
  ${AndIf} $PassiveMode <> 1
    MessageBox MB_OKCANCEL|MB_ICONINFORMATION "ToolDock has to close for this update.$\r$\n$\r$\n\
Commands that an AI app is running now will stop. If your AI is still working, let it finish first.$\r$\n$\r$\n\
Your chats stay. After the update, ToolDock shows if an AI app needs a restart." \
      /SD IDOK IDOK +3
    SetErrorLevel 1
    Quit
  ${EndIf}
!macroend

!macro NSIS_HOOK_PREINSTALL
  ${If} ${FileExists} "$INSTDIR\engine\tooldock-engine.exe"
    !insertmacro WARN_BEFORE_UPDATE
  ${EndIf}
  nsExec::Exec 'taskkill /F /IM tooldock.exe' ; It would delete the file below.
  Pop $0
  ${If} ${FileExists} "$LOCALAPPDATA\dev.tooldock.desktop\data\*.*"
    FileOpen $0 "${UPDATE_MARK}" w
    FileClose $0
  ${EndIf}
  !insertmacro STOP_ENGINE
  !insertmacro STOP_ENGINE ; A helper may have started one just before it saw the file.
  ; Files of an older version must not mix with the new ones.
  RMDir /r "$INSTDIR\engine"
!macroend

!macro NSIS_HOOK_POSTINSTALL
  Delete "${UPDATE_MARK}"
!macroend

; An update keeps the connections. A real uninstall removes ToolDock from the AI apps.
; A new installer runs the old uninstaller from its own folder. A real uninstall runs from a copy
; in the temporary folder, because a program cannot delete itself.
!macro NSIS_HOOK_PREUNINSTALL
  ${If} $EXEDIR == $INSTDIR
    !insertmacro WARN_BEFORE_UPDATE
  ${ElseIf} $UpdateMode <> 1
    nsExec::Exec '"$INSTDIR\engine\tooldock-engine.exe" disconnect-all'
    Pop $0
    nsExec::Exec 'taskkill /F /IM tooldock-connect.exe'
    Pop $0
    RMDir /r "$LOCALAPPDATA\dev.tooldock.desktop\data\connect"
  ${EndIf}
  !insertmacro STOP_ENGINE
!macroend

; Python may have left files that the installer did not create.
!macro NSIS_HOOK_POSTUNINSTALL
  RMDir /r "$INSTDIR\engine"
!macroend
