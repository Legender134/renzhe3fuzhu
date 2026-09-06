package io.github.ninjadaily.assistant;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/** Top-down BMP24: physical pixels, lossless RGB, no compression or scaling. */
final class LosslessFrame {
    private byte[] output;
    private int[] row;
    private boolean leased;
    private long owner;
    interface RowReader { void readRow(int y,int[] argb); }
    static byte[] encode(int width,int height,RowReader reader) {
        return new LosslessFrame().capture(0,width,height,reader);
    }
    synchronized void release(long token) { if(leased && owner==token) leased=false; }
    synchronized byte[] capture(long token,int width,int height,RowReader reader) {
        if(leased) throw new IllegalStateException("Previous frame is still owned by reader");
        long stride=((long)width*3+3)&~3L;
        if(width<=0 || height<=0 || stride>(Integer.MAX_VALUE-54L)/height)
            throw new IllegalArgumentException("Invalid frame dimensions");
        long size=54+stride*height;
        if(output==null || output.length!=(int)size) output=new byte[(int)size];
        ByteBuffer header=ByteBuffer.wrap(output).order(ByteOrder.LITTLE_ENDIAN);
        header.put((byte)'B').put((byte)'M').putInt((int)size).putInt(0).putInt(54);
        header.putInt(40).putInt(width).putInt(-height).putShort((short)1).putShort((short)24);
        header.putInt(0).putInt((int)(stride*height)).putInt(0).putInt(0).putInt(0).putInt(0);
        if(row==null || row.length!=width) row=new int[width];
        for(int y=0;y<height;y++) {
            reader.readRow(y,row);
            int offset=54+(int)(y*stride);
            for(int pixel:row) {
                output[offset++]=(byte)pixel;
                output[offset++]=(byte)(pixel>>>8);
                output[offset++]=(byte)(pixel>>>16);
            }
            while(offset<54+(y+1)*stride) output[offset++]=0;
        }
        owner=token; leased=true;
        return output;
    }
}
