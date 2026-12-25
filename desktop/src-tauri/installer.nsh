; AI apps keep the engine open, and Windows cannot replace a file that is in use.
!macro STOP_ENGINE
  nsExec::Exec 'taskkill /F /T /IM tooldock-engine.exe'
  Pop $0
  Sleep 500
!macroend

!macro NSIS_HOOK_PREINSTALL
  !insertmacro STOP_ENGINE
!macroend

; An update keeps the connections. A real uninstall removes ToolDock from the AI apps.
!macro NSIS_HOOK_PREUNINSTALL
  ${If} $UpdateMode <> 1
    nsExec::Exec '"$INSTDIR\engine\tooldock-engine.exe" disconnect-all'
    Pop $0
  ${EndIf}
  !insertmacro STOP_ENGINE
!macroend

; Python may have left files that the installer did not create.
!macro NSIS_HOOK_POSTUNINSTALL
  RMDir /r "$INSTDIR\engine"
!macroend
