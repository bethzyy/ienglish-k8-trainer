package com.k8trainer.app;

import android.content.Context;
import android.util.AttributeSet;
import android.widget.TextView;

/** 浮在 iEnglish 页面左上角的「← 回训练机」按钮。
 *  单独一个类是为了让无障碍服务能认出"这是浮按钮自己弹出来产生的窗口事件"（类名精确匹配），
 *  而不是靠 android.widget.* 这种模糊规则把自己的训练机页面也误忽略掉。 */
public class ReturnButton extends TextView {
    public ReturnButton(Context context) {
        super(context);
    }

    public ReturnButton(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    public ReturnButton(Context context, AttributeSet attrs, int defStyle) {
        super(context, attrs, defStyle);
    }
}
