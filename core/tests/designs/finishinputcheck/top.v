// Проверочная схема ядра (не пример для пользователя). Ожидаемое поведение:
// схема без такта, led повторяет инверсию кнопки S1. Нажатие S1 вызывает $finish:
// ядро завершает модель в момент нажатия (замечание MODEL_FINISH), led погашен.
module top (
    input  wire btn1,
    output wire led
);
    assign led = ~btn1;

    always @* if (btn1) $finish;
endmodule
