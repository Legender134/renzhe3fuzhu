package io.github.ninjadaily.assistant;

import org.junit.Test;
import static org.junit.Assert.*;

public class CaptureRequestTest {
    private CaptureRequest.Window window(int id,int display,int x,int y,int w,int h,
                                         String pkg,boolean application,boolean active,boolean focused) {
        return new CaptureRequest.Window(id,display,x,y,w,h,pkg,application,active,focused);
    }
    private CaptureRequest.Window game() { return window(7,0,0,0,1280,720,"game",true,true,true); }
    private CaptureRequest request(boolean windowCapture) {
        return new CaptureRequest(11,100,1280,720,1,game(),windowCapture);
    }
    @Test public void onlyModernGameUsesWindowCapture() {
        for(int sdk=30;sdk<=35;sdk++) {
            assertEquals(sdk>=34,CaptureRequest.useWindow(sdk,true));
            assertFalse(CaptureRequest.useWindow(sdk,false));
        }
    }
    @Test public void currentFullWindowAndFreshTimestampAreAccepted() {
        CaptureRequest r=request(true);
        assertTrue(r.valid(100,game(),1280,720,1));
        assertTrue(r.requested(150));
        assertTrue(r.accepts(200,151,game(),1280,720,1));
        assertFalse(r.deliverable(200));
        assertTrue(r.beginFinish());
        r.restored();
        assertTrue(r.deliverable(201));
    }
    @Test public void windowChangesNeverReuseOldPixelsEvenForSamePackage() {
        CaptureRequest.Window[] invalid={window(8,0,0,0,1280,720,"game",true,true,true),
            window(7,1,0,0,1280,720,"game",true,true,true),
            window(7,0,1,0,1280,720,"game",true,true,true),
            window(7,0,0,1,1280,720,"game",true,true,true),
            window(7,0,0,0,1279,720,"game",true,true,true),
            window(7,0,0,0,1280,719,"game",true,true,true),
            window(7,0,0,0,1280,720,"other",true,true,true),
            window(7,0,0,0,1280,720,"game",false,true,true),
            window(7,0,0,0,1280,720,"game",true,false,true),
            window(7,0,0,0,1280,720,"game",true,true,false),null};
        for(CaptureRequest.Window current:invalid) {
            CaptureRequest r=request(true);r.requested(150);
            assertFalse(r.valid(200,current,1280,720,1));
            assertFalse(r.accepts(200,151,current,1280,720,1));
        }
    }
    @Test public void windowCaptureRejectsPartialOrInvalidInitialWindow() {
        for(CaptureRequest.Window w:new CaptureRequest.Window[]{
            window(7,0,0,24,1280,696,"game",true,true,true),
            window(-1,0,0,0,1280,720,"game",true,true,true),
            window(7,1,0,0,1280,720,"game",true,true,true),
            window(7,0,0,0,1280,720,"game",false,true,true),
            window(7,0,0,0,1280,720,"game",true,false,true),
            window(7,0,0,0,1280,720,"game",true,true,false),null}) {
            CaptureRequest r=new CaptureRequest(11,100,1280,720,1,w,true);
            assertFalse(r.valid(200,w,1280,720,1));
        }
    }
    @Test public void ownAppDisplayCaptureKeepsExistingFullDisplayGeometry() {
        CaptureRequest.Window app=window(9,0,0,24,1280,696,"helper",true,true,true);
        CaptureRequest r=new CaptureRequest(11,100,1280,720,1,app,false);
        assertTrue(r.valid(200,app,1280,720,1));r.requested(200);
        assertTrue(r.accepts(201,200,app,1280,720,1));
        assertFalse(r.accepts(201,200,app,1280,696,1));
    }
    @Test public void originalTotalLimitAndGeometryCannotBeExtendedByRenderingOrEncoding() {
        CaptureRequest r=request(true);r.requested(200);
        assertFalse(r.valid(99,game(),1280,720,1));
        assertTrue(r.valid(1749,game(),1280,720,1));
        assertFalse(r.valid(1750,game(),1280,720,1));
        assertFalse(r.accepts(1750,1749,game(),1280,720,1));
        assertFalse(r.valid(300,game(),720,1280,1));
        assertFalse(r.valid(300,game(),1280,720,2));
        r.beginFinish();r.restored();assertFalse(r.deliverable(1750));
    }
    @Test public void screenshotMustFollowActualRequestAndCannotHaveFutureTimestamp() {
        CaptureRequest r=request(true);
        assertFalse(r.accepts(200,150,game(),1280,720,1));
        assertTrue(r.requested(250));
        assertFalse(r.accepts(300,249,game(),1280,720,1));
        assertFalse(r.accepts(300,301,game(),1280,720,1));
        assertFalse(r.requested(300));
    }
    @Test public void timeoutOrStopBeforeLateCallbackCannotRequestOrPublish() {
        CaptureRequest r=request(true);r.expire();
        assertFalse(r.requested(200));
        assertFalse(r.valid(200,game(),1280,720,1));
        assertFalse(r.accepts(200,150,game(),1280,720,1));
        assertTrue(r.beginFinish());r.restored();assertFalse(r.deliverable(200));
    }
    @Test public void completionClaimsCleanupExactlyOnceAndBlocksFurtherCallbacks() {
        CaptureRequest r=request(true);r.requested(200);
        assertTrue(r.beginFinish());assertFalse(r.beginFinish());
        assertFalse(r.accepts(300,201,game(),1280,720,1));
        assertFalse(r.deliverable(300));r.restored();assertTrue(r.deliverable(300));
        r.expire();assertFalse(r.deliverable(301));
    }
    @Test public void restorationAloneCannotPublishBeforeRequestOrCleanupClaim() {
        CaptureRequest r=request(false);r.restored();assertFalse(r.deliverable(200));
        r.requested(200);r.restored();assertFalse(r.deliverable(201));
        r.beginFinish();r.restored();assertTrue(r.deliverable(202));
        CaptureRequest neverRequested=request(false);neverRequested.beginFinish();neverRequested.restored();
        assertFalse(neverRequested.deliverable(200));
    }
    @Test public void restorationRequiresThisExactOverlayAndStillActiveToken() {
        CaptureRequest r=request(false);Object old=new Object(),current=new Object();
        assertTrue(r.mayRestore(old,old,11,true));
        assertFalse(r.mayRestore(old,current,11,true));
        assertFalse(r.mayRestore(old,old,12,true));
        assertFalse(r.mayRestore(old,old,11,false));
        assertFalse(r.mayRestore(null,null,11,true));
        r.expire();assertFalse(r.mayRestore(old,old,11,true));
    }
    @Test public void legacyCleanupRejectsSamePackageNewWindowBeforeRestoringItsOverlay() {
        CaptureRequest r=request(false);Object overlay=new Object();
        CaptureRequest.Window replacement=window(8,0,0,0,1280,720,"game",true,true,true);
        assertEquals(CaptureRequest.Cleanup.REJECT_REMOVE,
            r.cleanup(200,replacement,1280,720,1,true,overlay,overlay,11,true));
    }
    @Test public void modernCleanupRemovesOwnedVisibleOverlayWhenExactWindowChanges() {
        CaptureRequest r=request(true);Object overlay=new Object();
        CaptureRequest.Window replacement=window(8,0,0,0,1280,720,"game",true,true,true);
        assertEquals(CaptureRequest.Cleanup.REJECT_REMOVE,
            r.cleanup(200,replacement,1280,720,1,true,null,overlay,11,true));
    }
    @Test public void rejectedOldCleanupKeepsAnyNewerOverlayToken() {
        Object old=new Object(),replacement=new Object();
        for(boolean modern:new boolean[]{false,true}) {
            CaptureRequest r=request(modern);
            assertEquals(CaptureRequest.Cleanup.REJECT_KEEP,
                r.cleanup(200,game(),1280,720,1,true,modern?null:old,replacement,12,false));
            assertEquals(CaptureRequest.Cleanup.REJECT_KEEP,
                r.cleanup(200,null,1280,720,1,false,modern?null:old,replacement,12,false));
        }
    }
    @Test public void validCleanupRestoresOnlyBorrowedOverlayAndKeepsModernOverlayVisible() {
        Object overlay=new Object(),other=new Object();
        assertEquals(CaptureRequest.Cleanup.RESTORE,
            request(false).cleanup(200,game(),1280,720,1,true,overlay,overlay,11,true));
        assertEquals(CaptureRequest.Cleanup.KEEP,
            request(true).cleanup(200,game(),1280,720,1,true,null,overlay,11,true));
        assertEquals(CaptureRequest.Cleanup.KEEP,
            request(false).cleanup(200,game(),1280,720,1,true,other,overlay,11,true));
    }
    @Test public void expiredStoppedOrChangedGeometryCleanupCannotRestoreRunningLabel() {
        Object overlay=new Object();CaptureRequest r=request(false);
        assertEquals(CaptureRequest.Cleanup.REJECT_REMOVE,
            r.cleanup(1750,game(),1280,720,1,true,overlay,overlay,11,true));
        assertEquals(CaptureRequest.Cleanup.REJECT_REMOVE,
            r.cleanup(200,game(),1280,720,2,true,overlay,overlay,11,true));
        assertEquals(CaptureRequest.Cleanup.REJECT_REMOVE,
            r.cleanup(200,game(),1280,720,1,true,overlay,overlay,11,false));
        r.expire();
        assertEquals(CaptureRequest.Cleanup.REJECT_REMOVE,
            r.cleanup(200,game(),1280,720,1,true,overlay,overlay,11,true));
    }
}
