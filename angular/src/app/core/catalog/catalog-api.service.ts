import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  AdjustStockRequest,
  BatchDeleteProductsResult,
  Category,
  CreateCategoryRequest,
  CreateProductRequest,
  ImportProductsFileRequest,
  ImportProductsResult,
  MassPriceUpdateRequest,
  MassPriceUpdateResponse,
  Product,
  ProductExportField,
  StockMovement,
  UpdateProductRequest,
} from './catalog.models';

@Injectable({ providedIn: 'root' })
export class CatalogApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = environment.apiBaseUrl;

  listCategories(): Observable<Category[]> {
    return this.http.get<Category[]>(`${this.baseUrl}/categories`);
  }

  createCategory(payload: CreateCategoryRequest): Observable<Category> {
    return this.http.post<Category>(`${this.baseUrl}/categories`, payload);
  }

  deleteCategory(categoryId: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/categories/${categoryId}`);
  }

  listProducts(filters?: { categoryId?: string; search?: string }): Observable<Product[]> {
    let params = new HttpParams();
    if (filters?.categoryId) {
      params = params.set('category_id', filters.categoryId);
    }
    if (filters?.search?.trim()) {
      params = params.set('search', filters.search.trim());
    }
    return this.http.get<Product[]>(`${this.baseUrl}/products`, { params });
  }

  createProduct(payload: CreateProductRequest): Observable<Product> {
    return this.http.post<Product>(`${this.baseUrl}/products`, payload);
  }

  updateProduct(productId: string, payload: UpdateProductRequest): Observable<Product> {
    return this.http.put<Product>(`${this.baseUrl}/products/${productId}`, payload);
  }

  deleteProduct(productId: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/products/${productId}`);
  }

  batchDeleteProducts(productIds: string[]): Observable<BatchDeleteProductsResult> {
    return this.http.post<BatchDeleteProductsResult>(`${this.baseUrl}/products/batch/delete`, {
      product_ids: productIds,
    });
  }

  importProducts(payload: ImportProductsFileRequest): Observable<ImportProductsResult> {
    return this.http.post<ImportProductsResult>(`${this.baseUrl}/products/import`, payload);
  }

  exportProducts(
    format: 'xlsx' | 'csv',
    filters?: { categoryId?: string; search?: string; fields?: ProductExportField[] },
  ): Observable<Blob> {
    let params = new HttpParams().set('format', format);
    if (filters?.categoryId) {
      params = params.set('category_id', filters.categoryId);
    }
    if (filters?.search?.trim()) {
      params = params.set('search', filters.search.trim());
    }
    if (filters?.fields && filters.fields.length > 0) {
      params = params.set('fields', filters.fields.join(','));
    }
    return this.http.get(`${this.baseUrl}/products/export`, {
      params,
      responseType: 'blob',
    });
  }

  adjustStock(productId: string, payload: AdjustStockRequest): Observable<Product> {
    return this.http.post<Product>(
      `${this.baseUrl}/products/${productId}/stock-adjustments`,
      payload,
    );
  }

  listStockMovements(productId: string): Observable<StockMovement[]> {
    return this.http.get<StockMovement[]>(`${this.baseUrl}/products/${productId}/stock-movements`);
  }

  massUpdatePrices(payload: MassPriceUpdateRequest): Observable<MassPriceUpdateResponse> {
    return this.http.post<MassPriceUpdateResponse>(
      `${this.baseUrl}/products/mass-price-update`,
      payload,
    );
  }
}
