# One snapshot using the device's own uiautomator XML writer. The caller
# checks the live target twice; the stock dump command waits for idle on each read.
.class public final LFastWindow;
.super Ljava/lang/Object;

.method public static main([Ljava/lang/String;)V
    .locals 10

    new-instance v0, Lcom/android/uiautomator/core/UiAutomationShellWrapper;
    invoke-direct {v0}, Lcom/android/uiautomator/core/UiAutomationShellWrapper;-><init>()V
    invoke-virtual {v0}, Lcom/android/uiautomator/core/UiAutomationShellWrapper;->connect()V

    :start
    const/4 v1, 0x0
    invoke-virtual {v0, v1}, Lcom/android/uiautomator/core/UiAutomationShellWrapper;->setCompressedLayoutHierarchy(Z)V
    invoke-virtual {v0}, Lcom/android/uiautomator/core/UiAutomationShellWrapper;->getUiAutomation()Landroid/app/UiAutomation;
    move-result-object v2
    # Window registration is asynchronous after connect. Bound the idle wait
    # so a continuously animating app can still expose its current tree.
    const-wide/16 v3, 0x32
    const-wide/16 v5, 0x12c
    :wait_start
    invoke-virtual/range {v2 .. v6}, Landroid/app/UiAutomation;->waitForIdle(JJ)V
    :wait_end
    .catch Ljava/util/concurrent/TimeoutException; {:wait_start .. :wait_end} :snapshot
    :snapshot
    invoke-virtual {v2}, Landroid/app/UiAutomation;->getRootInActiveWindow()Landroid/view/accessibility/AccessibilityNodeInfo;
    move-result-object v3
    if-eqz v3, :finish

    new-instance v4, Ljava/io/File;
    aget-object v8, p0, v1
    invoke-direct {v4, v8}, Ljava/io/File;-><init>(Ljava/lang/String;)V
    invoke-static {}, Landroid/hardware/display/DisplayManagerGlobal;->getInstance()Landroid/hardware/display/DisplayManagerGlobal;
    move-result-object v8
    invoke-virtual {v8, v1}, Landroid/hardware/display/DisplayManagerGlobal;->getRealDisplay(I)Landroid/view/Display;
    move-result-object v8
    invoke-virtual {v8}, Landroid/view/Display;->getRotation()I
    move-result v5
    new-instance v9, Landroid/graphics/Point;
    invoke-direct {v9}, Landroid/graphics/Point;-><init>()V
    invoke-virtual {v8, v9}, Landroid/view/Display;->getRealSize(Landroid/graphics/Point;)V
    iget v6, v9, Landroid/graphics/Point;->x:I
    iget v7, v9, Landroid/graphics/Point;->y:I
    invoke-static/range {v3 .. v7}, Lcom/android/uiautomator/core/AccessibilityNodeInfoDumper;->dumpWindowToFile(Landroid/view/accessibility/AccessibilityNodeInfo;Ljava/io/File;III)V
    :finish
    .catchall {:start .. :finish} :failed
    invoke-virtual {v0}, Lcom/android/uiautomator/core/UiAutomationShellWrapper;->disconnect()V
    const/4 v1, 0x0
    invoke-static {v1}, Ljava/lang/System;->exit(I)V
    return-void

    :failed
    move-exception v1
    invoke-virtual {v0}, Lcom/android/uiautomator/core/UiAutomationShellWrapper;->disconnect()V
    throw v1
.end method
