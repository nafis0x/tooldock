; AI apps keep the engine open, and Windows cannot replace a file that is in use.
!macro STOP_ENGINE
  nsExec::Exec 'taskkill /F /T /IM tooldock-engine.exe'
  Pop $0
  Sleep 500
!macroend

; Open AI apps lose ToolDock during an update. Say so before it happens, and how to fix it.
; A silent update does not ask. Exit code 1 tells the new installer that the user said no.
!macro WARN_BEFORE_UPDATE
  ${If} $UpdateMode <> 1
  ${AndIf} $PassiveMode <> 1
    MessageBox MB_OKCANCEL|MB_ICONINFORMATION "ToolDock has to close for this update.$\r$\n$\r$\n\
If an AI app is still working, let it finish first.$\r$\n$\r$\n\
After the update, restart your AI apps, such as Codex or Claude Code. Your chats stay." \
      /SD IDOK IDOK +3
    SetErrorLevel 1
    Quit
  ${EndIf}
!macroend

!macro NSIS_HOOK_PREINSTALL
  ${If} ${FileExists} "$INSTDIR\engine\tooldock-engine.exe"
    !insertmacro WARN_BEFORE_UPDATE
  ${EndIf}
  !insertmacro STOP_ENGINE
  ; Files of an older version must not mix with the new ones.
  RMDir /r "$INSTDIR\engine"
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
  ${EndIf}
  !insertmacro STOP_ENGINE
!macroend

; Python may have left files that the installer did not create.
!macro NSIS_HOOK_POSTUNINSTALL
  RMDir /r "$INSTDIR\engine"
!macroend
