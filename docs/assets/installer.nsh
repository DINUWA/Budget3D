; Custom NSIS Welcome Page with full-bleed background image for Budget3D Studio
!ifndef BUILD_UNINSTALLER
  Var Budget3DWelcomeDialog
  Var Budget3DWelcomeBgCtl
  Var Budget3DWelcomeBgImg
  Var Budget3DWelcomeTitle
  Var Budget3DWelcomeTitleFont
  Var Budget3DWelcomeSubtitle
  Var Budget3DWelcomeSubtitleFont
  Var Budget3DWelcomeBody
  Var Budget3DWelcomeBodyFont

  !macro customWelcomePage
    !include nsDialogs.nsh
    !insertmacro MUI_PAGE_INIT
    !insertmacro MUI_PAGE_FUNCTION_FULLWINDOW

    PageEx custom
      PageCallbacks Budget3DWelcomePre Budget3DWelcomeLeave
    PageExEnd

    Function Budget3DWelcomePre
      ${if} ${isUpdated}
        Abort
      ${endif}

      InitPluginsDir
      File "/oname=$PLUGINSDIR\welcome-bg.bmp" "${PROJECT_DIR}\..\docs\assets\installerBackground.bmp"

      nsDialogs::Create 1044
      Pop $Budget3DWelcomeDialog
      ${If} $Budget3DWelcomeDialog == error
        Abort
      ${EndIf}
      nsDialogs::SetRTL $(^RTL)
      SetCtlColors $Budget3DWelcomeDialog "" "09031A"

      ; Labels created before the background bitmap and placed above it in Z-order
      ${NSD_CreateLabel} 18u 24u 165u 36u "Welcome to$\r$\nBudget3D Studio"
      Pop $Budget3DWelcomeTitle
      SetCtlColors $Budget3DWelcomeTitle "FFFFFF" "transparent"
      CreateFont $Budget3DWelcomeTitleFont "$(^Font)" "16" "700"
      SendMessage $Budget3DWelcomeTitle ${WM_SETFONT} $Budget3DWelcomeTitleFont 0

      ${NSD_CreateLabel} 18u 64u 165u 16u "Version ${VERSION}  |  Image to 3D Studio"
      Pop $Budget3DWelcomeSubtitle
      SetCtlColors $Budget3DWelcomeSubtitle "C4B5FD" "transparent"
      CreateFont $Budget3DWelcomeSubtitleFont "$(^Font)" "9" "600"
      SendMessage $Budget3DWelcomeSubtitle ${WM_SETFONT} $Budget3DWelcomeSubtitleFont 0

      ${NSD_CreateLabel} 18u 90u 154u 82u "Setup will guide you through installing Budget3D Studio on your computer.$\r$\n$\r$\nClick Next to choose installation options, or Cancel to exit Setup."
      Pop $Budget3DWelcomeBody
      SetCtlColors $Budget3DWelcomeBody "E2E8F0" "transparent"
      CreateFont $Budget3DWelcomeBodyFont "$(^Font)" "9" "400"
      SendMessage $Budget3DWelcomeBody ${WM_SETFONT} $Budget3DWelcomeBodyFont 0

      ${NSD_CreateBitmap} 0u 0u 100% 100% ""
      Pop $Budget3DWelcomeBgCtl
      ${NSD_SetStretchedImage} $Budget3DWelcomeBgCtl "$PLUGINSDIR\welcome-bg.bmp" $Budget3DWelcomeBgImg
      ; Send background bitmap to HWND_BOTTOM (1) so transparent labels draw cleanly over it
      System::Call 'user32::SetWindowPos(p $Budget3DWelcomeBgCtl, p 1, i 0, i 0, i 0, i 0, i 0x0013)'

      Call muiPageLoadFullWindow
      nsDialogs::Show
      Call muiPageUnloadFullWindow

      ${NSD_FreeImage} $Budget3DWelcomeBgImg
    FunctionEnd

    Function Budget3DWelcomeLeave
    FunctionEnd
  !macroend
!endif
