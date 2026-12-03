package com.example.shop;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;

/**
 * Keeps track of customer orders and works out their totals.
 */
public class OrderService {

    private static final BigDecimal FREE_SHIPPING_THRESHOLD = new BigDecimal("50.00");
    private static final BigDecimal SHIPPING_FEE = new BigDecimal("7.99");

    private final Map<String, Order> orders = new HashMap<>();
    private int nextId = 1;

    public Order createOrder(String customerId,
                             List<LineItem> items,
                             String shippingAddress,
                             boolean expressDelivery) {
        if (customerId == null || customerId.isEmpty()) {
            throw new IllegalArgumentException("customerId must not be empty");
        }
        Objects.requireNonNull(items, "items must not be null");
        BigDecimal subtotal = BigDecimal.ZERO;
        for (LineItem item : items) {
            subtotal = subtotal.add(item.unitPrice().multiply(BigDecimal.valueOf(item.quantity())));
        }
        BigDecimal shipping = shippingFor(subtotal, expressDelivery);
        String id = String.format("ORD-%05d", nextId++);
        Order order = new Order(id, customerId, new ArrayList<>(items), subtotal.add(shipping), shippingAddress);
        orders.put(id, order);
        return order;
    }

    private BigDecimal shippingFor(BigDecimal subtotal, boolean expressDelivery) {
        if (!expressDelivery
                && subtotal.compareTo(FREE_SHIPPING_THRESHOLD) >= 0
                && subtotal.signum() > 0) {
            return BigDecimal.ZERO;
        }
        return expressDelivery ? SHIPPING_FEE.multiply(BigDecimal.valueOf(2)) : SHIPPING_FEE;
    }

    public Order findOrder(String id) {
        Order order = orders.get(id);
        if (order == null) {
            throw new IllegalStateException("No order with id " + id);
        }
        return order;
    }

    public boolean cancelOrder(String id) {
        return orders.remove(id) != null;
    }

    public String summarize(String id) {
        Order order = findOrder(id);
        return "Order " + order.id() + " for customer " + order.customerId()
                + " contains " + order.items().size() + " item(s), total " + order.total();
    }

    public int countOrdersFor(String customerId) {
        int count = 0;
        for (Order order : orders.values()) {
            if (order.customerId().equals(customerId)) {
                count++;
            }
        }
        return count;
    }

    public record LineItem(String sku, BigDecimal unitPrice, int quantity) {
    }

    public record Order(String id, String customerId, List<LineItem> items, BigDecimal total, String shippingAddress) {
    }
}
