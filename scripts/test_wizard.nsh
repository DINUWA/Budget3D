; Exercise real Modern UI page callbacks on a miniature installer.
; These functions are compiled only into isolated test builds.
Function ContinueTest
  System::Call 'user32::PostMessageW(p $HWNDPARENT, i 0x111, p 1, p 0)'
FunctionEnd

Function SelectTestFolder
  ; WM_SETTEXT updates the actual directory page edit control.
  SendMessage $mui.DirectoryPage.Directory 0x000C 0 "STR:$EXEDIR\Wizard පරීක්ෂණ\Studio"
  FileOpen $0 "$EXEDIR\directory-page.txt" a
  FileSeek $0 0 END
  FileWrite $0 "shown$\r$\n"
  FileClose $0
  Call ContinueTest
FunctionEnd
