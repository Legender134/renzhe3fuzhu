package io.github.ninjadaily.assistant;

import org.junit.Test;
import static org.junit.Assert.*;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

public class LosslessFrameTest {
    @Test public void reusesStorageOnlyAfterOwnerReleases() {
        LosslessFrame frame=new LosslessFrame();
        byte[] first=frame.capture(7,3,2,(y,row)->java.util.Arrays.fill(row,0xff123456));
        try { frame.capture(8,3,2,(y,row)->{}); fail("Unreleased frame must not be overwritten"); }
        catch(IllegalStateException expected) { }
        frame.release(8);
        try { frame.capture(8,3,2,(y,row)->{}); fail("Wrong owner released frame"); }
        catch(IllegalStateException expected) { }
        frame.release(7);
        assertSame(first,frame.capture(8,3,2,(y,row)->java.util.Arrays.fill(row,0xffabcdef)));
        frame.release(8);
    }
    @Test public void preservesColorDimensionsOrientationAndRowPadding() throws Exception {
        int[][] pixels={{0xffff0000,0xff00ff00,0xff0000ff},
                        {0xff123456,0xffabcdef,0xffffffff}};
        byte[] encoded=LosslessFrame.encode(3,2,(y,row)->System.arraycopy(pixels[y],0,row,0,3));
        assertEquals(54+12*2,encoded.length);
        assertEquals('B',encoded[0]); assertEquals('M',encoded[1]);
        ByteBuffer header=ByteBuffer.wrap(encoded).order(ByteOrder.LITTLE_ENDIAN);
        assertEquals(54,header.getInt(10)); assertEquals(3,header.getInt(18));
        assertEquals(-2,header.getInt(22)); assertEquals(24,header.getShort(28));
        for(int y=0;y<2;y++) {
            for(int x=0;x<3;x++) {
                int offset=54+y*12+x*3;
                int rgb=0xff000000 | (encoded[offset]&255) | ((encoded[offset+1]&255)<<8) | ((encoded[offset+2]&255)<<16);
                assertEquals(pixels[y][x],rgb);
            }
            for(int pad=9;pad<12;pad++) assertEquals(0,encoded[54+y*12+pad]);
        }
    }
    @Test(expected=IllegalArgumentException.class) public void rejectsOverflow() {
        LosslessFrame.encode(Integer.MAX_VALUE,2,(y,row)->{});
    }
}
