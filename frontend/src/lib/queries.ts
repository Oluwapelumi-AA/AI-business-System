"use client";

import { useQuery } from "@tanstack/react-query";

import {
  api,
  type Country,
  type Customer,
  type CustomerPage,
  type Me,
  type MyAccess,
  type MyBusiness,
  type Product,
  type ProductCategory,
  type ProductPage,
} from "@/lib/api";

export const keys = {
  me: ["me"] as const,
  businesses: ["businesses"] as const,
  access: (id: string) => ["business", id, "access"] as const,
  members: (id: string) => ["business", id, "members"] as const,
  invitations: (id: string) => ["business", id, "invitations"] as const,
  roles: (id: string) => ["business", id, "roles"] as const,
  audit: (id: string) => ["business", id, "audit"] as const,
  countries: ["countries"] as const,
  categories: (id: string) => ["business", id, "categories"] as const,
  products: (id: string, status?: string) => ["business", id, "products", status ?? "all"] as const,
  customers: (id: string, status?: string) => ["business", id, "customers", status ?? "all"] as const,
};

export const useCategories = (businessId: string, enabled = true) =>
  useQuery({
    queryKey: keys.categories(businessId),
    queryFn: () => api<ProductCategory[]>(`/v1/businesses/${businessId}/categories`),
    enabled,
  });

function listParams(status?: string): string {
  const params = new URLSearchParams({ limit: "100" });
  if (status) params.set("status", status);
  return params.toString();
}

export const useProducts = (businessId: string, status?: "active" | "archived", enabled = true) =>
  useQuery({
    queryKey: keys.products(businessId, status),
    queryFn: () => api<ProductPage>(`/v1/businesses/${businessId}/products?${listParams(status)}`),
    enabled,
  });

export const useCustomers = (businessId: string, status?: "active" | "archived", enabled = true) =>
  useQuery({
    queryKey: keys.customers(businessId, status),
    queryFn: () => api<CustomerPage>(`/v1/businesses/${businessId}/customers?${listParams(status)}`),
    enabled,
  });

export const useMe = () => useQuery({ queryKey: keys.me, queryFn: () => api<Me>("/v1/auth/me") });

export const useMyBusinesses = (enabled = true) =>
  useQuery({ queryKey: keys.businesses, queryFn: () => api<MyBusiness[]>("/v1/businesses"), enabled });

export const useAccess = (businessId: string) =>
  useQuery({ queryKey: keys.access(businessId), queryFn: () => api<MyAccess>(`/v1/businesses/${businessId}/me`) });

export const useCountries = () =>
  useQuery({ queryKey: keys.countries, queryFn: () => api<Country[]>("/v1/reference/countries"), staleTime: Infinity });

const LAST_BUSINESS = "last-business-id";

export function rememberBusiness(id: string) {
  try {
    localStorage.setItem(LAST_BUSINESS, id);
  } catch {
    /* storage may be unavailable */
  }
}

export function lastBusiness(): string | null {
  try {
    return localStorage.getItem(LAST_BUSINESS);
  } catch {
    return null;
  }
}
