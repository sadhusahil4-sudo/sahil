$(document).ready(function () {
    // Sidebar Toggle
    $('#sidebarCollapse').on('click', function () {
        $('#sidebar').toggleClass('active');
    });

    // Auto-calculate remaining amount in payment modal
    $('#paymentAmount').on('input', function() {
        const totalFee = parseFloat($('#totalFeeAmount').val()) || 0;
        const paidAmount = parseFloat($(this).val()) || 0;
        const remaining = totalFee - paidAmount;
        $('#remainingAmount').val(remaining.toFixed(2));
    });

    // Confirmation for delete actions
    $('.confirm-delete').on('click', function(e) {
        if(!confirm('Are you sure you want to delete this? This action cannot be undone.')) {
            e.preventDefault();
        }
    });

    // Form validation
    (function () {
        'use strict'
        var forms = document.querySelectorAll('.needs-validation')
        Array.prototype.slice.call(forms)
            .forEach(function (form) {
                form.addEventListener('submit', function (event) {
                    if (!form.checkValidity()) {
                        event.preventDefault()
                        event.stopPropagation()
                    }
                    form.classList.add('was-validated')
                }, false)
            })
    })()

    // Show/Hide Password
    $('.toggle-password').click(function() {
        $(this).toggleClass('fa-eye fa-eye-slash');
        var input = $($(this).attr('toggle'));
        if (input.attr('type') == 'password') {
            input.attr('type', 'text');
        } else {
            input.attr('type', 'password');
        }
    });

    // Print Receipt
    $('#printReceipt').click(function() {
        window.print();
    });
});
